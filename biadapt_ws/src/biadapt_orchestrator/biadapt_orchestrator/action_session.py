from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import auto, Enum
import inspect
import logging
from typing import Any

from biadapt_skill.msg import (
    ExecutionHeartbeat,
    SafetyStopRequest,
    WatchdogStatus,
)
from rclpy.action import ActionClient, ActionServer, CancelResponse
from rclpy.action.server import ServerGoalHandle
from rclpy.node import Node
from rclpy.qos import (
    DurabilityPolicy,
    QoSProfile,
    ReliabilityPolicy,
)
from rclpy.task import Future

from .run_metadata import (
    fill_result_metadata,
    goal_id_to_string,
    log_context,
    request_run_id,
)


class SessionState(Enum):
    RUNNING = auto()
    CANCELING = auto()
    CANCELED = auto()
    SUCCEEDED = auto()
    FAILED = auto()


_TERMINAL_STATES = frozenset({
    SessionState.SUCCEEDED,
    SessionState.FAILED,
    SessionState.CANCELED,
})
_LOGGER = logging.getLogger(__name__)


@dataclass
class ChildOutcome:
    action_name: str
    response: Any
    error: str = ''


class Workflow(ABC):

    @abstractmethod
    def start(self, session: GoalSession) -> None:
        ...

    @abstractmethod
    def on_child_result(self, session: GoalSession, outcome: ChildOutcome) -> None:
        ...

    @abstractmethod
    def build_cancel_result(self, session: GoalSession) -> Any:
        ...

    def heartbeat_fields(self, session: GoalSession) -> dict:
        del session
        return {}


class GoalSession:
    def __init__(
        self,
        server_goal: ServerGoalHandle,
        workflow: Workflow,
        result_type,
        run_id: str = '',
    ) -> None:
        self._server_goal = server_goal
        self._workflow = workflow
        self._result_type = result_type
        self._goal_id = goal_id_to_string(server_goal)
        self._run_id = run_id

        self.result_future: Future = Future()

        self._state: SessionState = SessionState.RUNNING
        self._child_goal = None
        self._cancel_requested = False
        self._cancel_pending = False

    @property
    def is_terminal(self) -> bool:
        return self._state in _TERMINAL_STATES

    @property
    def goal_id(self) -> str:
        return self._goal_id

    @property
    def run_id(self) -> str:
        return self._run_id

    @property
    def state(self) -> SessionState:
        return self._state

    @property
    def workflow(self) -> Workflow | None:
        return self._workflow

    def matches(self, run_id: str, goal_id: str) -> bool:
        return self._run_id == run_id and self._goal_id == goal_id

    def start(self) -> None:
        if self._workflow is None or self.is_terminal:
            return
        self._workflow.start(self)

    def request_cancel(self) -> bool:
        if self.is_terminal:
            return False
        self._cancel_requested = True
        self._state = SessionState.CANCELING
        if self._child_goal is None:
            self._cancel_pending = True
        else:
            try:
                self._child_goal.cancel_goal_async()
            except Exception:
                _LOGGER.exception('cancel child goal failed')
        return True

    def finish_cancel(self) -> bool:
        if self.is_terminal or not self._cancel_requested:
            return False
        self._finish(SessionState.CANCELED, None)
        return True

    def _finish(self, terminal: SessionState, result: Any) -> None:
        if self.is_terminal:
            return
        if self._cancel_requested:
            terminal = SessionState.CANCELED
        self._state = terminal
        workflow = self._workflow
        self._workflow = None
        child_goal = self._child_goal
        self._child_goal = None
        server_goal = self._server_goal
        self._server_goal = None
        future = self.result_future

        try:
            if terminal == SessionState.CANCELED and workflow is not None:
                try:
                    result = workflow.build_cancel_result(self)
                except Exception:
                    _LOGGER.exception('build_cancel_result failed')
            if result is None:
                try:
                    result = self._result_type()
                except Exception:
                    _LOGGER.exception('cannot build a fallback result')
            if child_goal is not None and terminal != SessionState.SUCCEEDED:
                try:
                    child_goal.cancel_goal_async()
                except Exception:
                    _LOGGER.exception('cancel child goal failed')
            try:
                if terminal == SessionState.SUCCEEDED:
                    server_goal.succeed()
                elif terminal == SessionState.CANCELED:
                    server_goal.canceled()
                else:
                    server_goal.abort()
            except Exception:
                _LOGGER.exception('goal terminal transition failed')
        finally:
            if not future.done():
                future.set_result(result)

    def succeed(self, result: Any) -> None:
        self._finish(SessionState.SUCCEEDED, result)

    def fail(self, result: Any) -> None:
        self._finish(SessionState.FAILED, result)

    def call_child(self, action_client: ActionClient, action_name: str, goal, feedback_cb) -> None:
        if not self._check_session_state_valid():
            return
        if not action_client.server_is_ready():
            self._deliver_outcome(
                action_name,
                ChildOutcome(
                    action_name=action_name,
                    response=None,
                    error=f'{action_name}: action server unavailable',
                ),
            )
            return

        future: Future = action_client.send_goal_async(goal, feedback_callback=feedback_cb)
        future.add_done_callback(
            lambda f, name=action_name: self._on_child_goal(f, name)
        )

    def _on_child_goal(self, future: Future, action_name: str) -> None:
        try:
            child_result = future.result()
        except Exception as exc:
            self._deliver_outcome(
                action_name, ChildOutcome(action_name, f'{action_name}: {exc}'))
            return

        if child_result is None or not child_result.accepted:
            self._deliver_outcome(
                action_name, ChildOutcome(action_name, f'{action_name}: rejected'))
            return

        if not self.is_terminal:
            self._child_goal = child_result
        should_cancel = (
            (not self.is_terminal)
            and (self._cancel_requested or self._cancel_pending)
        )
        self._cancel_pending = False

        if self.is_terminal:
            try:
                # Parent ended while child is still running; cancel and collect.
                child_result.cancel_goal_async()
                child_result.get_result_async()
            except Exception:
                _LOGGER.exception('cleanup of late child failed')
            return

        if should_cancel:
            try:
                child_result.cancel_goal_async()
            except Exception:
                _LOGGER.exception('cancel child goal failed')

        child_result.get_result_async().add_done_callback(
            lambda f, handle=child_result, name=action_name:
            self._on_child_result(f, handle, name)
        )

    def _on_child_result(self, future: Future, child_result, action_name: str) -> None:
        if child_result is not self._child_goal:
            return
        self._child_goal = None
        if not self._check_session_state_valid():
            return

        try:
            response = future.result()
        except Exception as exc:
            outcome = ChildOutcome(action_name=action_name, response=None, error=str(exc))
        else:
            outcome = ChildOutcome(action_name=action_name, response=response)
        self._deliver_outcome(action_name, outcome)

    def publish_feedback(self, feedback) -> None:
        if self.is_terminal:
            return
        self._server_goal.publish_feedback(feedback)

    def _deliver_outcome(self, action_name: str, outcome: ChildOutcome) -> None:
        if not self._check_session_state_valid():
            return
        if self._workflow is None:
            return

        try:
            self._workflow.on_child_result(self, outcome)
        except Exception:
            _LOGGER.exception('on_child_result failed, action=%s', action_name)
            self._finish(SessionState.FAILED, None)

    def _check_session_state_valid(self) -> bool:
        detail = ''
        is_valid = True
        if self.is_terminal:
            is_valid = False
            detail = f'state:{self._state} is not ready'
        if self._cancel_requested:
            is_valid = False
            detail = 'will cancel'
            self._finish(SessionState.CANCELED, None)
        if is_valid:
            return True

        frame = inspect.currentframe()
        caller = frame.f_back if frame else None
        if caller is not None:
            caller_str = f'{caller.f_code.co_filename}:{caller.f_lineno}:{caller.f_code.co_name}'
        else:
            caller_str = '<unknown>'
        _LOGGER.warning(f'{caller_str}: {detail}')
        return False


class SupervisedActionServer:
    """Wrap an ActionServer with watchdog stop and alarm gating."""

    def __init__(
        self,
        node: Node,
        action_type,
        action_name: str,
        result_type,
        workflow_factory,
    ) -> None:
        self.node = node
        self._action_type = action_type
        self._action_name = action_name
        self._result_type = result_type
        self._workflow_factory = workflow_factory
        self.session: GoalSession | None = None
        self.watchdog_alarm = False

        qos = QoSProfile(
            depth=50,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )
        self._status_sub = node.create_subscription(
            WatchdogStatus, '/watchdog/health', self._on_watchdog_status, qos,
        )
        self._stop_sub = node.create_subscription(
            SafetyStopRequest, '/watchdog/stop_request', self._on_stop_request, qos,
        )
        self._server = ActionServer(
            node,
            action_type,
            action_name,
            execute_callback=self._execute_cb,
            cancel_callback=self._cancel_cb,
        )

    async def _execute_cb(self, goal_handle):
        if self.watchdog_alarm:
            return self._reject_result(goal_handle, 'watchdog alarm latched')
        current = self.session
        if current is not None and not current.is_terminal:
            return self._reject_result(goal_handle, 'action server is busy')

        run_id = request_run_id(goal_handle.request.run_id, self.node)
        goal_id = goal_id_to_string(goal_handle)
        try:
            workflow = self._workflow_factory(goal_handle, run_id, goal_id)
        except Exception as exc:
            self.node.get_logger().error(f'unable to create workflow: {exc}')
            return self._reject_result(goal_handle, f'workflow error: {exc}')
        session = GoalSession(
            goal_handle, workflow, self._result_type, run_id=run_id,
        )
        self.session = session
        self.node.get_logger().info(
            f'{log_context(run_id, goal_id, 0)} accepted action request'
        )

        try:
            session.start()
            return await session.result_future
        except Exception as exc:
            self.node.get_logger().error(
                f'{log_context(run_id, goal_id, 0)} unexpected error: {exc}'
            )
            result = self._error_result(run_id, goal_id, f'internal error: {exc}')
            session.fail(result)
            return await session.result_future
        finally:
            if self.session is session:
                self.session = None

    def _cancel_cb(self, goal_handle):
        session = self.session
        if session is None:
            return CancelResponse.REJECT
        if not session.matches(
            request_run_id(goal_handle.request.run_id, self.node),
            goal_id_to_string(goal_handle),
        ):
            return CancelResponse.REJECT
        if not session.request_cancel():
            return CancelResponse.REJECT
        return CancelResponse.ACCEPT

    def _on_watchdog_status(self, message: WatchdogStatus) -> None:
        self.watchdog_alarm = message.state == 'alarm'

    def _on_stop_request(self, message: SafetyStopRequest) -> None:
        session = self.session
        if session is None or session.is_terminal:
            return
        if session.matches(message.run_id, message.goal_id):
            session.request_cancel()

    def _reject_result(self, goal_handle, reason: str):
        run_id = request_run_id(goal_handle.request.run_id, self.node)
        goal_id = goal_id_to_string(goal_handle)
        goal_handle.abort()
        return self._error_result(run_id, goal_id, reason)

    def _error_result(self, run_id: str, goal_id: str, reason: str):
        result = self._result_type()
        fields = result.get_fields_and_field_types()
        if 'success' in fields:
            result.success = False
        if 'message' in fields:
            result.message = reason
        if 'failed_reason' in fields:
            result.failed_reason = reason
        fill_result_metadata(result, run_id, goal_id, 0)
        return result


class HeartbeatPublisher:
    """Publish the active session and workflow state at a fixed rate."""

    def __init__(self, node: Node, server: SupervisedActionServer, node_name: str) -> None:
        self.node = node
        self.server = server
        self.node_name = node_name
        self.publisher = node.create_publisher(
            ExecutionHeartbeat,
            '/watchdog/heartbeat',
            QoSProfile(depth=50, reliability=ReliabilityPolicy.RELIABLE),
        )
        self.timer = node.create_timer(0.1, self._publish)

    def _publish(self) -> None:
        message = ExecutionHeartbeat()
        message.header.stamp = self.node.get_clock().now().to_msg()
        message.node_name = self.node_name
        session = self.server.session
        if session is None or session.is_terminal:
            message.active = False
            message.state = 'idle'
            message.phase = 'idle'
            self.publisher.publish(message)
            return

        fields = {}
        workflow = session.workflow
        if workflow is not None:
            fields = workflow.heartbeat_fields(session)
        message.active = True
        message.run_id = session.run_id
        message.goal_id = session.goal_id
        message.step_id = int(fields.get('step_id', 0))
        message.step_token = str(
            fields.get(
                'step_token',
                f'{session.run_id}:{session.goal_id}:{message.step_id}:0',
            )
        )
        message.state = (
            'canceling' if session.state == SessionState.CANCELING else 'running'
        )
        message.phase = str(fields.get('phase', 'running'))
        message.current_skill = str(fields.get('current_skill', ''))
        message.requested_duration_s = float(
            fields.get('requested_duration_s', 0.0)
        )
        self.publisher.publish(message)
