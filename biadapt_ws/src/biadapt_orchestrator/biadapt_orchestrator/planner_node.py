import hashlib
import json
import os

from ament_index_python.packages import get_package_share_directory
from biadapt_skill.action import ExecuteSkillSeq, PlanAndExecute
from biadapt_skill.msg import SkillStep
import rclpy
from rclpy.action import ActionClient, ActionServer
from rclpy.action.server import ServerGoalHandle
from rclpy.node import Node
from rclpy.task import Future
import yaml

from .llm import LLMConfig, LLMError, make_llm_client
from .run_metadata import (
    fill_result_metadata,
    goal_id_to_string,
    log_context,
    request_run_id,
)
from .skill_manage import SkillManage
from .world_state_manage import WorldStateManage

PROMPT_VERSION = 'plan-v1'
PLAN_SCHEMA_VERSION = 'plan-schema-v1'

PLAN_SCHEMA = {
    'type': 'object',
    'properties': {
        'steps': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'skill_name': {'type': 'string'},
                    'params': {'type': 'object'},
                },
                'required': ['skill_name', 'params'],
            },
        },
    },
    'required': ['steps'],
}


class PlannerErr(Exception):
    pass


class PlannerNode(Node):

    def __init__(self):
        super().__init__('planning_llm')

        self.world_state_manage_ = WorldStateManage(self, worldStateIsPub=False)
        self.skill_manage_ = SkillManage(self, self.world_state_manage_)
        self.executor_client_ = ActionClient(self, ExecuteSkillSeq, '/execute_skill_sequence')
        self.plan_execute_server_ = ActionServer(
            self, PlanAndExecute, '/plan_and_execute', self.plan_execute_cb
        )

        self.declare_parameter('run_id', '')
        self.run_id_ = ''
        self.goal_id_ = ''
        self.step_id_ = -1

        self.goal_handle_: ServerGoalHandle | None = None
        self.completion_future_: Future | None = None
        self.current_steps_ = None

        share = get_package_share_directory('biadapt_orchestrator')
        cfg_path = os.path.join(share, 'config', 'planner.yaml')
        with open(cfg_path, encoding='utf-8') as f:
            llm_cfg_dict = yaml.safe_load(f)['llm']
        try:
            self.cfg_ = LLMConfig.from_dict(llm_cfg_dict, os.environ)
        except LLMError as exc:
            self.get_logger().fatal(f'config llm failed, reason: {exc}')
            raise
        self.llm_ = make_llm_client(self.cfg_)

    async def plan_execute_cb(self, goal_handle: ServerGoalHandle):
        if self.goal_handle_:
            result = PlanAndExecute.Result()
            result.success = False
            result.message = 'plan_execute is busy'
            fill_result_metadata(
                result,
                request_run_id(goal_handle.request.run_id, self),
                goal_id_to_string(goal_handle),
                -1,
            )
            goal_handle.abort()
            return result
        self.goal_handle_ = goal_handle
        self.run_id_ = request_run_id(goal_handle.request.run_id, self)
        self.goal_id_ = goal_id_to_string(goal_handle)
        self.step_id_ = -1
        self.completion_future_ = Future()
        future = self.completion_future_
        self.instruction_ = goal_handle.request.instruction
        self.context_json_ = goal_handle.request.context_json
        self.retry_count_ = 0
        self.current_steps_ = []
        self._logger.info(f'{log_context(self.run_id_, self.goal_id_, -1)} accepted plan request')
        self._run_next()
        return await future

    def _succeed(self):
        if self.goal_handle_ is None:
            return
        result = PlanAndExecute.Result()
        result.success = True
        result.message = 'plan and execute success'
        result.steps = self.current_steps_
        fill_result_metadata(result, self.run_id_, self.goal_id_, self.step_id_)
        self._finish(result)

    def _abort(self, reason: str, executeReason: ExecuteSkillSeq.Result | None = None):
        if self.goal_handle_ is None:
            return
        result = PlanAndExecute.Result()
        result.success = False
        result.message = reason
        result.steps = self.current_steps_
        if executeReason:
            result.failed_index = executeReason.failed_index
            result.failed_skill = executeReason.failed_skill
            result.message += f', executeErr:{executeReason.failed_reason}'
        fill_result_metadata(result, self.run_id_, self.goal_id_, self.step_id_)
        self._logger.error(
            f'{log_context(self.run_id_, self.goal_id_, self.step_id_)} {result.message}'
        )
        self._finish(result)

    def _on_canceled(self):
        if self.goal_handle_ is None:
            return
        result = PlanAndExecute.Result()
        result.success = False
        result.message = 'goal is canceled'
        fill_result_metadata(result, self.run_id_, self.goal_id_, self.step_id_)
        self._logger.warn(
            f'{log_context(self.run_id_, self.goal_id_, self.step_id_)} {result.message}'
        )
        self._finish(result)

    def _finish(self, result: PlanAndExecute.Result):
        goal_handle = self.goal_handle_
        future = self.completion_future_
        self.goal_handle_ = None
        self.completion_future_ = None
        if goal_handle:
            if result.success:
                goal_handle.succeed()
            else:
                goal_handle.abort()
        if future and not future.done():
            future.set_result(result)

    def _feedback(self, phase, executeFb: ExecuteSkillSeq.Feedback | None = None):
        if self.goal_handle_ is None:
            return
        fb = PlanAndExecute.Feedback()
        fb.phase = phase
        fb.retry_count = self.retry_count_
        if executeFb:
            fb.current_index = executeFb.current_index
            fb.current_skill = executeFb.current_skill
            self.step_id_ = executeFb.current_index
        fb.run_id = self.run_id_
        fb.goal_id = self.goal_id_
        fb.step_id = self.step_id_
        self.goal_handle_.publish_feedback(fb)

    def _run_next(self):
        if self.goal_handle_ and self.goal_handle_.is_cancel_requested:
            return self._on_canceled()

        steps = None
        last_err = None
        for i in range(self.cfg_.max_retries + 1):
            try:
                steps = self.plan(self.instruction_)
                break
            except PlannerErr as e:
                last_err = e
                self.retry_count_ = i + 1
                self._feedback('retrying')
                self.instruction_ = f'{self.instruction_}\n上次输出错误：{e}，请修正'
        if steps is None:
            return self._abort(f'plan failed after {self.retry_count_} retries: {last_err}')

        self.current_steps_ = steps
        self._feedback('executing')
        self._execute_steps(steps)

    def _execute_steps(self, steps):
        goal = ExecuteSkillSeq.Goal()
        goal.run_id = self.run_id_
        goal.steps = steps
        future = self.executor_client_.send_goal_async(
            goal, feedback_callback=self._on_exec_feedback
        )
        future.add_done_callback(self._on_exec_goal_response)

    def _on_exec_goal_response(self, future):
        try:
            goal_handle = future.result()
        except Exception as e:
            return self._abort(f'_on_exec_goal_response goal response failed: {e}')
        if goal_handle is None or not goal_handle.accepted:
            return self._abort('executor rejected goal')
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._on_exec_result)

    def _on_exec_result(self, future):
        try:
            response = future.result()
        except Exception as e:
            return self._abort(f'_on_exec_result goal response failed: {e}')
        result = response.result
        if result.success:
            return self._succeed()
        self._abort('execute failed', result)

    def _on_exec_feedback(self, feedbackMsg):
        self.step_id_ = feedbackMsg.feedback.current_index
        return self._feedback('executing', feedbackMsg.feedback)

    def plan(self, instruction: str) -> list[SkillStep]:
        messages = self._build_messages(instruction)
        prompt_hash = hashlib.sha256(
            json.dumps(messages, ensure_ascii=False, sort_keys=True).encode('utf-8')
        ).hexdigest()
        schema_hash = hashlib.sha256(
            json.dumps(PLAN_SCHEMA, ensure_ascii=False, sort_keys=True).encode('utf-8')
        ).hexdigest()
        self._logger.info('======================prompt======================')
        self._logger.info(json.dumps(messages, ensure_ascii=False, indent=2))
        self._logger.info('======================prompt======================')
        result = self.llm_.plan(messages, PLAN_SCHEMA)
        metadata = dict(getattr(self.llm_, 'last_metadata', {}) or {})
        metadata.update({
            'run_id': getattr(self, 'run_id_', ''),
            'goal_id': getattr(self, 'goal_id_', ''),
            'prompt_version': PROMPT_VERSION,
            'prompt_hash': prompt_hash,
            'schema_version': PLAN_SCHEMA_VERSION,
            'schema_hash': schema_hash,
            'temperature': getattr(getattr(self, 'cfg_', None), 'temperature', None),
        })
        self._logger.info(
            'LLM_METADATA ' + json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        )
        self._logger.info('======================result======================')
        self._logger.info(json.dumps(result, ensure_ascii=False, indent=2))
        self._logger.info('======================result======================')
        steps = self._validate_steps(result.get('steps', []))
        return self._to_skill_steps(steps)

    def _build_messages(self, instruction: str) -> list[dict]:
        system = (
            '你是双臂机器人任务规划器。只输出 JSON，不要解释。\n'
            f'可用技能(技能使用需要满足前置条件)：{self._build_avaiable_skills()}\n'
            f'可用的控制器：active_controller='
            f'{list(self.world_state_manage_.controller_active_list_)}\n'
            f'世界状态：obj_state={self.world_state_manage_.obj_state}\n'
            f'输出格式：{json.dumps(PLAN_SCHEMA)}\n'
            f'示例：\n'
            '1. 把方块拿起来: {"steps": [{"skill_name": "navigate_to_pose", '
            '"params": {"target": "table_edge"}},\n'
            '{"skill_name": "dual_arm_pick", "params": {"object": "cube"}}]}\n'
            '2. 把方块举高: {"steps": [{"skill_name": "dual_arm_vertical", '
            '"params": {"direction": "up"}}]}\n'
            '3. 复位: {"steps": [{"skill_name": "dual_arm_reset", "params": {}}]}\n'
        )
        if self.context_json_:
            system += f'额外上下文：{self.context_json_}\n'
        return [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': instruction},
        ]

    def _build_avaiable_skills(self):
        contracts = {
            n: c
            for n, c in self.skill_manage_.contracts.items()
            if n in self.world_state_manage_.available_skills_
        }
        lines = []
        for name, c in sorted(contracts.items()):
            params = json.loads(c.params_json or '{}')
            params_text = json.dumps(params, ensure_ascii=False)
            pre = ', '.join(c.preconditions) or '(none)'
            lines.append(f'- {name}: params={params_text}; preconditions={pre}')
        return '\n'.join(lines)

    def _validate_steps(self, raw_steps: list) -> list[dict]:
        effects = []
        for i, step in enumerate(raw_steps):
            name = step.get('skill_name')
            if name not in self.world_state_manage_.available_skills_:
                raise PlannerErr(f'step {i}: skill {name} unavailable')
            ok, reason = self.skill_manage_.check_preconditions(name, effects)
            if not ok:
                raise PlannerErr(f'preconditions of {name} is not match, reason:{reason}')
            params = step.get('params', {})
            ok, reason = self.skill_manage_.check_skill_params(name, params)
            if not ok:
                raise PlannerErr(f'step {i} {name}: {reason}')
            effects += self.skill_manage_.contracts[name].effects
        return raw_steps

    def _to_skill_steps(self, raw_steps: list) -> list[SkillStep]:
        out = []
        for step in raw_steps:
            s = SkillStep()
            s.skill_name = step['skill_name']
            s.params_json = json.dumps(step.get('params', {}))
            out.append(s)
        return out


def main():
    rclpy.init()
    node = PlannerNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
