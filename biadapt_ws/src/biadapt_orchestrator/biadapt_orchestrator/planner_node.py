from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os

from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_share_directory
from biadapt_skill.action import ExecuteSkillSeq, PlanAndExecute
from biadapt_skill.msg import SkillStep
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
import yaml

from .action_session import (
    ChildOutcome,
    GoalSession,
    HeartbeatPublisher,
    SessionState,
    SupervisedActionServer,
    Workflow,
)
from .llm import LLMConfig, LLMError, make_llm_client
from .run_metadata import fill_result_metadata, log_context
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


class PlannerWorkflow(Workflow):
    def __init__(self, node, skill_manage, executor_client,
                 instruction: str, context_json: str,
                 run_id: str, goal_id: str) -> None:
        self.node = node
        self.skill_manage = skill_manage
        self.executor_client = executor_client
        self.instruction = instruction
        self.context_json = context_json
        self.run_id = run_id
        self.goal_id = goal_id

        self.steps = []
        self.retry_count = 0
        self.step_id = -1
        self.current_skill = ''
        self.phase = 'planning'

    def start(self, session: GoalSession) -> None:
        self.phase = 'planning'
        self._publish_feedback(session, 'planning')
        self._submit_plan(session)

    def heartbeat_fields(self, session: GoalSession) -> dict:
        """Expose planning/execution phase and a changing step token."""
        del session
        if self.phase == 'planning':
            token = f'{self.run_id}:{self.goal_id}:-1:{self.retry_count}'
        elif self.phase == 'executing':
            token = f'{self.run_id}:{self.goal_id}:{self.step_id}:exec'
        else:
            token = f'{self.run_id}:{self.goal_id}:{self.step_id}:0'
        return {
            'phase': self.phase,
            'step_id': self.step_id,
            'current_skill': self.current_skill,
            'requested_duration_s': 0.0,
            'step_token': token,
        }

    def on_child_result(self, session: GoalSession, outcome: ChildOutcome) -> None:
        if outcome.error:
            session.fail(self._fail_result(outcome.error))
            return

        response = outcome.response
        if response is None:
            session.fail(self._fail_result('empty result response'))
            return
        if response.status == GoalStatus.STATUS_CANCELED:
            session.fail(self._fail_result('executor goal canceled'))
            return

        result = response.result
        if result is None:
            session.fail(self._fail_result('empty result message'))
            return
        if result.success:
            session.succeed(self._succeed_result())
            return
        session.fail(self._fail_result('execute failed', result))

    def on_plan_failed(self, session: GoalSession, exc: Exception) -> None:
        if session.is_terminal:
            return
        session.fail(self._fail_result(f'plan failed: {exc}'))

    def on_plan_result(self, session: GoalSession, raw_result, request) -> None:
        if session.is_terminal:
            return
        if session.state == SessionState.CANCELING:
            session.finish_cancel()
            return
        try:
            steps = self.node.process_plan_result(
                request, raw_result, self.run_id, self.goal_id
            )
        except PlannerErr as exc:
            if self.retry_count < self.node.cfg_.max_retries:
                self.retry_count += 1
                self.instruction = (
                    f'{self.instruction}\n上次输出错误：{exc}，请修正'
                )
                self._publish_feedback(session, 'retrying')
                self._submit_plan(session)
            else:
                session.fail(self._fail_result(
                    f'plan failed after {self.retry_count} retries'
                ))
            return
        except Exception as exc:
            session.fail(self._fail_result(f'plan failed: {exc}'))
            return

        self.steps = steps
        if not self.steps:
            session.fail(self._fail_result(
                f'plan failed after {self.retry_count} retries'
            ))
            return

        self.phase = 'executing'
        self._publish_feedback(session, 'executing')
        goal = ExecuteSkillSeq.Goal()
        goal.run_id = self.run_id
        goal.steps = self.steps
        session.call_child(
            self.executor_client,
            'execute_skill_sequence',
            goal,
            feedback_cb=lambda msg: self._on_exec_feedback(session, msg),
        )

    def _submit_plan(self, session: GoalSession) -> None:
        if session.is_terminal:
            return
        if session.state == SessionState.CANCELING:
            session.finish_cancel()
            return
        try:
            request = self.node.prepare_plan_request(
                self.instruction,
                self.context_json,
                self.run_id,
                self.goal_id,
            )
        except Exception as exc:
            session.fail(self._fail_result(f'prompt build failed: {exc}'))
            return
        self.node.submit_plan_job(session, self, request)

    def build_cancel_result(self, session: GoalSession) -> PlanAndExecute.Result:
        result = PlanAndExecute.Result()
        result.success = False
        result.message = 'goal is canceled'
        result.steps = self.steps
        fill_result_metadata(result, self.run_id, self.goal_id, self.step_id)
        self.node.get_logger().warning(
            f'{log_context(self.run_id, self.goal_id, self.step_id)} '
            f'{result.message}')
        return result

    def _on_exec_feedback(self, session: GoalSession, msg) -> None:
        if session.is_terminal:
            return
        self.step_id = msg.feedback.current_index
        self.current_skill = msg.feedback.current_skill
        self._publish_feedback(session, 'executing', msg.feedback)

    def _publish_feedback(self, session: GoalSession, phase: str, execute_fb=None) -> None:
        fb = PlanAndExecute.Feedback()
        fb.phase = phase
        fb.retry_count = self.retry_count
        if execute_fb is not None:
            fb.current_index = execute_fb.current_index
            fb.current_skill = execute_fb.current_skill
        fb.run_id = self.run_id
        fb.goal_id = self.goal_id
        fb.step_id = self.step_id
        session.publish_feedback(fb)

    def _succeed_result(self) -> PlanAndExecute.Result:
        result = PlanAndExecute.Result()
        result.success = True
        result.message = 'plan and execute success'
        result.steps = self.steps
        fill_result_metadata(result, self.run_id, self.goal_id, self.step_id)
        return result

    def _fail_result(self, reason: str, execute_result=None) -> PlanAndExecute.Result:
        result = PlanAndExecute.Result()
        result.success = False
        result.message = reason
        result.steps = self.steps
        if execute_result is not None:
            result.failed_index = execute_result.failed_index
            result.failed_skill = execute_result.failed_skill
            result.message += f', executeErr:{execute_result.failed_reason}'
        fill_result_metadata(result, self.run_id, self.goal_id, self.step_id)
        self.node.get_logger().error(
            f'{log_context(self.run_id, self.goal_id, self.step_id)} '
            f'{result.message}')
        return result


class PlannerNode(Node):

    def __init__(self) -> None:
        super().__init__('planning_llm')

        self.world_state_manage_ = WorldStateManage(self, worldStateIsPub=False)
        self.skill_manage_ = SkillManage(self, self.world_state_manage_)
        self.executor_client_ = ActionClient(self, ExecuteSkillSeq, '/execute_skill_sequence')

        self.declare_parameter('run_id', '')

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

        self._llm_pool = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix='planner_llm',
        )
        self._plan_job = None
        self._plan_timer = self.create_timer(0.05, self._poll_plan)

        def workflow_factory(goal_handle, run_id, goal_id):
            return PlannerWorkflow(
                self,
                self.skill_manage_,
                self.executor_client_,
                goal_handle.request.instruction,
                goal_handle.request.context_json,
                run_id,
                goal_id,
            )

        self.plan_execute_server_ = SupervisedActionServer(
            self,
            PlanAndExecute,
            '/plan_and_execute',
            PlanAndExecute.Result,
            workflow_factory,
        )
        self.heartbeat_ = HeartbeatPublisher(
            self, self.plan_execute_server_, 'planning_llm',
        )

    def prepare_plan_request(self, instruction: str, context_json: str,
                             run_id: str, goal_id: str) -> dict:
        """Build messages and hashes on the ROS thread."""
        messages = self._build_messages(instruction, context_json)
        prompt_hash = hashlib.sha256(
            json.dumps(messages, ensure_ascii=False, sort_keys=True).encode('utf-8')
        ).hexdigest()
        schema_hash = hashlib.sha256(
            json.dumps(PLAN_SCHEMA, ensure_ascii=False, sort_keys=True).encode('utf-8')
        ).hexdigest()
        self._logger.info('======================prompt======================')
        self._logger.info(json.dumps(messages, ensure_ascii=False, indent=2))
        self._logger.info('======================prompt======================')
        return {
            'messages': messages,
            'prompt_hash': prompt_hash,
            'schema_hash': schema_hash,
            'run_id': run_id,
            'goal_id': goal_id,
        }

    def submit_plan_job(self, session: GoalSession, workflow, request: dict) -> None:
        """Run only the HTTP LLM call in a worker thread."""
        future = self._llm_pool.submit(
            self.llm_.plan,
            request['messages'],
            PLAN_SCHEMA,
        )
        self._plan_job = {
            'future': future,
            'session': session,
            'workflow': workflow,
            'request': request,
        }

    def _poll_plan(self) -> None:
        job = self._plan_job
        if job is None or not job['future'].done():
            return
        self._plan_job = None
        session = job['session']
        if session.is_terminal:
            return
        if session.state == SessionState.CANCELING:
            session.finish_cancel()
            return
        try:
            raw_result = job['future'].result()
        except Exception as exc:
            job['workflow'].on_plan_failed(session, exc)
            return
        job['workflow'].on_plan_result(
            session, raw_result, job['request']
        )

    def process_plan_result(self, request: dict, raw_result, run_id: str,
                            goal_id: str) -> list[SkillStep]:
        """Validate and convert an LLM response on the ROS thread."""
        metadata = dict(getattr(self.llm_, 'last_metadata', {}) or {})
        metadata.update({
            'run_id': run_id,
            'goal_id': goal_id,
            'prompt_version': PROMPT_VERSION,
            'prompt_hash': request['prompt_hash'],
            'schema_version': PLAN_SCHEMA_VERSION,
            'schema_hash': request['schema_hash'],
            'temperature': getattr(getattr(self, 'cfg_', None), 'temperature', None),
        })
        self._logger.info(
            'LLM_METADATA ' + json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        )
        self._logger.info('======================result======================')
        self._logger.info(json.dumps(raw_result, ensure_ascii=False, indent=2))
        self._logger.info('======================result======================')
        steps = self._validate_steps(raw_result.get('steps', []))
        return self._to_skill_steps(steps)

    def plan(self, instruction: str, context_json: str = '',
             run_id: str = '', goal_id: str = '') -> list[SkillStep]:
        """Plan synchronously for tests and direct callers."""
        run_id = run_id or getattr(self, 'run_id_', '')
        goal_id = goal_id or getattr(self, 'goal_id_', '')
        request = self.prepare_plan_request(
            instruction, context_json, run_id, goal_id
        )
        raw_result = self.llm_.plan(request['messages'], PLAN_SCHEMA)
        return self.process_plan_result(
            request, raw_result, run_id, goal_id
        )

    def _build_messages(self, instruction: str, context_json: str) -> list[dict]:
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
        if context_json:
            system += f'额外上下文：{context_json}\n'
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

    def close(self) -> None:
        """Stop the worker pool before the node is destroyed."""
        self._llm_pool.shutdown(wait=False, cancel_futures=True)


def main():
    rclpy.init()
    node = PlannerNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f'Error: {e}')
    finally:
        node.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
