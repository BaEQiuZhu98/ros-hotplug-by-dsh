import json

from action_msgs.msg import GoalStatus
from biadapt_skill.action import ExecuteSkillSeq
from biadapt_skill.msg import SkillResult, SkillStep
import rclpy
from rclpy.action import ActionServer
from rclpy.action.server import ServerGoalHandle
from rclpy.node import Node
from rclpy.task import Future

from .run_metadata import (
    fill_result_metadata,
    goal_id_to_string,
    log_context,
    request_run_id,
)
from .skill_manage import SkillManage
from .world_state_manage import WorldStateManage


class ExecutorNode(Node):

    def __init__(self):
        super().__init__('skill_executor')
        self.world_state_manage = WorldStateManage(self, worldStateIsPub=True)
        self.skill_manage = SkillManage(self, world_state=self.world_state_manage)

        self.goal_handle_: ServerGoalHandle | None = None
        self.completion_future_: Future | None = None
        self.steps_: list[SkillStep] = []
        self.index_ = 0

        self.declare_parameter('run_id', '')
        self.run_id_ = ''
        self.goal_id_ = ''

        self.executor_srv_ = ActionServer(
            self, ExecuteSkillSeq, '/execute_skill_sequence', self.execute_cb
        )

    # 外部回调
    async def execute_cb(self, goal_handle: ServerGoalHandle):
        if self.goal_handle_ is not None:
            result = ExecuteSkillSeq.Result()
            result.success = False
            result.failed_reason = 'executor is busy'
            fill_result_metadata(
                result,
                request_run_id(goal_handle.request.run_id, self),
                goal_id_to_string(goal_handle),
                0,
            )
            goal_handle.abort()
            return result
        self.goal_handle_ = goal_handle
        self.run_id_ = request_run_id(goal_handle.request.run_id, self)
        self.goal_id_ = goal_id_to_string(goal_handle)
        self.steps_ = goal_handle.request.steps
        self.index_ = 0
        self.completion_future_ = Future()
        self._logger.info(
            f'{log_context(self.run_id_, self.goal_id_, 0)} accepted sequence of '
            f'{len(self.steps_)} steps'
        )
        future = self.completion_future_
        self._run_next()
        return await future

    def _current_step_id(self):
        if not self.steps_:
            return 0
        return min(self.index_, len(self.steps_) - 1)

    # 成功 失败 取消 反馈
    def _succeed(self):
        if self.goal_handle_ is None:
            return
        result = ExecuteSkillSeq.Result()
        result.success = True
        fill_result_metadata(result, self.run_id_, self.goal_id_, self._current_step_id())
        self._finish(result)

    def _abort(self, reason: str):
        if self.goal_handle_ is None:
            return
        result = ExecuteSkillSeq.Result()
        result.success = False
        result.failed_index = self.index_
        result.failed_skill = self.steps_[self.index_].skill_name
        result.failed_reason = f'{result.failed_skill} is exectue failed, reason: {reason}'
        fill_result_metadata(result, self.run_id_, self.goal_id_, self._current_step_id())
        self._logger.error(
            f'{log_context(self.run_id_, self.goal_id_, self._current_step_id())} '
            f'{result.failed_reason}'
        )
        self._finish(result)

    def _on_canceled(self):
        if self.goal_handle_ is None:
            return
        result = ExecuteSkillSeq.Result()
        result.success = False
        result.failed_index = self.index_
        result.failed_skill = self.steps_[self.index_].skill_name
        result.failed_reason = f'{result.failed_skill} is canceled'
        fill_result_metadata(result, self.run_id_, self.goal_id_, self._current_step_id())
        self._logger.warn(
            f'{log_context(self.run_id_, self.goal_id_, self._current_step_id())} '
            f'{result.failed_reason}'
        )
        self._finish(result)

    def _finish(self, result):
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

    def _feedback(self):
        if self.goal_handle_ is None:
            return
        fb = ExecuteSkillSeq.Feedback()
        fb.current_index = self.index_
        fb.current_skill = self.steps_[self.index_].skill_name
        fb.run_id = self.run_id_
        fb.goal_id = self.goal_id_
        fb.step_id = self.index_
        self.goal_handle_.publish_feedback(fb)

    # 状态机
    def _run_next(self):
        if self.index_ >= len(self.steps_):
            self._succeed()
            return
        step = self.steps_[self.index_]
        if self.goal_handle_ and self.goal_handle_.is_cancel_requested:
            return self._on_canceled()
        if not self.world_state_manage.check_skill_avaiable(step.skill_name):
            return self._abort(f'not support skill name {step.skill_name}')
        is_ok, reason = self.skill_manage.check_preconditions(step.skill_name)
        if not is_ok:
            return self._abort(reason)
        self._call_skill(step.skill_name, step.params_json)

    def _on_skill_done(self):
        self.skill_manage.update_effect(self.steps_[self.index_].skill_name)
        self._feedback()
        self.index_ += 1
        if self.index_ > len(self.steps_):
            return self._abort(f'invalid index {self.index_}')
        self._run_next()

    # skill异步调用链
    def _call_skill(self, skill_name: str, skill_params: str):
        client = self.skill_manage.action_clients[skill_name]
        if not client.wait_for_server(timeout_sec=5):
            return self._abort('action server unavailable')
        self._logger.info(
            f'{log_context(self.run_id_, self.goal_id_, self.index_)} '
            f'exectue skill, name is {skill_name}, params is {skill_params}'
        )
        try:
            goal = self._build_goal(skill_name, skill_params)
        except Exception as e:
            return self._abort(f'build goal failed: {e}')
        future: Future = client.send_goal_async(goal)
        future.add_done_callback(self._on_goal_response)

    def _on_goal_response(self, future: Future):
        try:
            goal_handle = future.result()
        except Exception as e:
            return self._abort(f'_on_goal_response goal response failed: {e}')
        if goal_handle is None or not goal_handle.accepted:
            return self._abort('goal rejected')
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._on_result)

    def _on_result(self, future: Future):
        try:
            response = future.result()
        except Exception as e:
            return self._abort(f'_on_result goal response failed: {e}')
        if response is None:
            return self._abort('empty result response')
        if response.status == GoalStatus.STATUS_CANCELED:
            return self._on_canceled()

        result: SkillResult = response.result.result
        reason = result.message or f'action aborted, status={response.status}'
        if not result.success:
            return self._abort(reason)
        self._on_skill_done()

    def _build_goal(self, skill_name: str, skill_params: str):
        action_type = self.skill_manage.action_types[skill_name]
        goal = action_type.Goal()
        params = json.loads(skill_params or '{}')
        for key, value in params.items():
            if key not in goal.get_fields_and_field_types():
                raise ValueError(f'{skill_name}: unknown field {key}')
            setattr(goal, key, value)
        if 'run_id' in goal.get_fields_and_field_types():
            goal.run_id = self.run_id_
        if 'step_id' in goal.get_fields_and_field_types():
            goal.step_id = self.index_
        return goal


def main():
    rclpy.init()
    node = ExecutorNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
