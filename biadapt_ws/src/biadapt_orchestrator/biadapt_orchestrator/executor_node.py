import json

from action_msgs.msg import GoalStatus
from biadapt_skill.action import ExecuteSkillSeq
import rclpy
from rclpy.node import Node

from .action_session import (
    ChildOutcome,
    GoalSession,
    HeartbeatPublisher,
    SupervisedActionServer,
    Workflow,
)
from .run_metadata import fill_result_metadata, log_context
from .skill_manage import SkillManage
from .world_state_manage import WorldStateManage


class ExecutorWorkflow(Workflow):
    def __init__(self, node: Node, skill_manage: SkillManage,
                 world_state: WorldStateManage, steps,
                 run_id: str, goal_id: str) -> None:
        self.node = node
        self.skill_manage = skill_manage
        self.world_state = world_state
        self.steps = list(steps)
        self.run_id = run_id
        self.goal_id = goal_id
        self.index = 0

    def start(self, session: GoalSession) -> None:
        self._start_current(session)

    def heartbeat_fields(self, session: GoalSession) -> dict:
        """Report the current step and wait duration to the watchdog."""
        del session
        if self.index >= len(self.steps):
            return {'phase': 'executing', 'step_id': self.index}
        step = self.steps[self.index]
        duration = 0.0
        if step.skill_name == 'wait':
            try:
                duration = float(json.loads(step.params_json or '{}').get('duration', 0.0))
            except (TypeError, ValueError):
                duration = 0.0
        return {
            'phase': 'executing',
            'step_id': self.index,
            'current_skill': step.skill_name,
            'requested_duration_s': duration,
            'step_token': f'{self.run_id}:{self.goal_id}:{self.index}:0',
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
            session.fail(self._fail_result('action canceled'))
            return

        result = response.result.result
        if result is None:
            session.fail(self._fail_result('empty result message'))
            return
        if not result.success:
            reason = result.failed_reason or (f'action aborted, status={response.status}')
            session.fail(self._fail_result(reason))
            return

        self.skill_manage.update_effect(self.steps[self.index].skill_name)
        self.index += 1
        self._start_current(session)

    def build_cancel_result(self, session: GoalSession) -> ExecuteSkillSeq.Result:
        result = ExecuteSkillSeq.Result()
        result.success = False
        result.failed_index = self.index
        result.failed_skill = self._current_skill_name()
        result.failed_reason = f'{result.failed_skill} is canceled'
        fill_result_metadata(result, self.run_id, self.goal_id, self._current_step_id())
        self.node.get_logger().warning(
            f'{log_context(self.run_id, self.goal_id, self._current_step_id())} '
            f'{result.failed_reason}'
        )
        return result

    def _current_step_id(self) -> int:
        if not self.steps:
            return 0
        return min(self.index, len(self.steps) - 1)

    def _current_skill_name(self) -> str:
        if self.index < len(self.steps):
            return self.steps[self.index].skill_name
        return ''

    def _start_current(self, session: GoalSession) -> None:
        if self.index >= len(self.steps):
            session.succeed(self._succeed_result())
            return

        step = self.steps[self.index]
        if not self.world_state.check_skill_avaiable(step.skill_name):
            session.fail(self._fail_result(f'not support skill name {step.skill_name}'))
            return

        ok, reason = self.skill_manage.check_preconditions(step.skill_name)
        if not ok:
            session.fail(self._fail_result(reason))
            return

        self._publish_feedback(session)
        self._call_skill(session, step)

    def _call_skill(self, session: GoalSession, step) -> None:
        client = self.skill_manage.action_clients[step.skill_name]
        if not client.server_is_ready():
            session.fail(self._fail_result('action server unavailable'))
            return

        self.node.get_logger().info(
            f'{log_context(self.run_id, self.goal_id, self.index)} '
            f'execute skill, name is {step.skill_name}, '
            f'params is {step.params_json}'
        )
        try:
            goal = self._build_goal(step.skill_name, step.params_json)
        except Exception as exc:
            session.fail(self._fail_result(f'build goal failed: {exc}'))
            return
        session.call_child(client, step.skill_name, goal, feedback_cb=None)

    def _build_goal(self, skill_name: str, skill_params: str):
        action_type = self.skill_manage.action_types[skill_name]
        goal = action_type.Goal()
        params = json.loads(skill_params or '{}')
        for key, value in params.items():
            if key not in goal.get_fields_and_field_types():
                raise ValueError(f'{skill_name}: unknown field {key}')
            setattr(goal, key, value)
        fields = goal.get_fields_and_field_types()
        if 'run_id' in fields:
            goal.run_id = self.run_id
        if 'step_id' in fields:
            goal.step_id = self.index
        return goal

    def _publish_feedback(self, session: GoalSession) -> None:
        fb = ExecuteSkillSeq.Feedback()
        fb.current_index = self.index
        fb.current_skill = self._current_skill_name()
        fb.run_id = self.run_id
        fb.goal_id = self.goal_id
        fb.step_id = self.index
        session.publish_feedback(fb)

    def _succeed_result(self) -> ExecuteSkillSeq.Result:
        result = ExecuteSkillSeq.Result()
        result.success = True
        fill_result_metadata(
            result, self.run_id, self.goal_id, self._current_step_id())
        return result

    def _fail_result(self, reason: str) -> ExecuteSkillSeq.Result:
        result = ExecuteSkillSeq.Result()
        result.success = False
        result.failed_index = self.index
        result.failed_skill = self._current_skill_name()
        result.failed_reason = (
            f'{result.failed_skill} execute failed, reason: {reason}')
        fill_result_metadata(
            result, self.run_id, self.goal_id, self._current_step_id())
        self.node.get_logger().error(
            f'{log_context(self.run_id, self.goal_id, self._current_step_id())} '
            f'{result.failed_reason}'
        )
        return result


class ExecutorNode(Node):

    def __init__(self) -> None:
        super().__init__('skill_executor')
        self.world_state_manage = WorldStateManage(self, worldStateIsPub=True)
        self.skill_manage = SkillManage(self, world_state=self.world_state_manage)

        self.declare_parameter('run_id', '')

        def workflow_factory(goal_handle, run_id, goal_id):
            return ExecutorWorkflow(
                self,
                self.skill_manage,
                self.world_state_manage,
                goal_handle.request.steps,
                run_id,
                goal_id,
            )

        self.executor_srv_ = SupervisedActionServer(
            self,
            ExecuteSkillSeq,
            '/execute_skill_sequence',
            ExecuteSkillSeq.Result,
            workflow_factory,
        )
        self.heartbeat_ = HeartbeatPublisher(
            self, self.executor_srv_, 'skill_executor',
        )


def main():
    rclpy.init()
    node = ExecutorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f'Error: {e}')
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
