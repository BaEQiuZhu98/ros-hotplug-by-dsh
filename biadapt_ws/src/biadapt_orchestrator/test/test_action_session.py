"""Tests for GoalSession and the supervised action-server boundary."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
import uuid

from biadapt_orchestrator.action_session import (
    GoalSession,
    SessionState,
    SupervisedActionServer,
)
from biadapt_skill.action import ExecuteSkillSeq
from biadapt_skill.msg import SafetyStopRequest, WatchdogStatus
import pytest
from rclpy.action import CancelResponse


class FakeGoalHandle:
    """Minimal ServerGoalHandle double."""

    def __init__(self, run_id: str = 'run-1') -> None:
        self.goal_id = SimpleNamespace(uuid=uuid.uuid4().bytes)
        self.request = SimpleNamespace(run_id=run_id)
        self.succeed_calls = 0
        self.canceled_calls = 0
        self.abort_calls = 0

    def succeed(self):
        self.succeed_calls += 1

    def canceled(self):
        self.canceled_calls += 1

    def abort(self):
        self.abort_calls += 1

    def publish_feedback(self, feedback):
        del feedback


class FakeWorkflow:
    """Workflow double recording lifecycle calls."""

    def __init__(self) -> None:
        self.started = 0
        self.outcomes = []
        self.cancel_results = 0

    def start(self, session):
        self.started += 1

    def on_child_result(self, session, outcome):
        self.outcomes.append(outcome)

    def build_cancel_result(self, session):
        self.cancel_results += 1
        return ExecuteSkillSeq.Result()

    def heartbeat_fields(self, session):
        return {'phase': 'executing', 'step_id': 0, 'step_token': 'token'}


class FakeClient:
    """Action client double exposing readiness only."""

    def __init__(self, ready=True) -> None:
        self.ready = ready
        self.sent = []

    def server_is_ready(self):
        return self.ready

    def send_goal_async(self, goal, feedback_callback=None):
        del feedback_callback
        self.sent.append(goal)
        raise AssertionError('canceled session must not send a child goal')


class FakeNode:
    """Node double exposing run_id and logger."""

    def __init__(self) -> None:
        self.logger = SimpleNamespace(
            info=lambda message: None,
            error=lambda message: None,
        )

    def get_parameter(self, name):
        assert name == 'run_id'
        return SimpleNamespace(value='node-run')

    def get_logger(self):
        return self.logger


class FakeSession:
    """Session double for supervised-server tests."""

    def __init__(self, run_id='run-1', goal_id='goal-1', terminal=False) -> None:
        self.run_id = run_id
        self.goal_id = goal_id
        self.is_terminal = terminal
        self.cancel_requests = 0

    def matches(self, run_id, goal_id):
        return self.run_id == run_id and self.goal_id == goal_id

    def request_cancel(self):
        self.cancel_requests += 1
        return True


@pytest.fixture
def fake_goal():
    """Return one accepted-looking goal handle."""
    return FakeGoalHandle()


def test_goal_session_matches_run_and_goal(fake_goal):
    """Match stop messages using both run and goal IDs."""
    session = GoalSession(fake_goal, FakeWorkflow(), ExecuteSkillSeq.Result, 'run-1')
    assert session.matches('run-1', session.goal_id)
    assert not session.matches('run-2', session.goal_id)
    assert not session.matches('run-1', 'different-goal')


def test_request_cancel_completes_when_no_child_exists(fake_goal):
    """A canceled session with no child must still reach a terminal state."""
    workflow = FakeWorkflow()
    session = GoalSession(fake_goal, workflow, ExecuteSkillSeq.Result, 'run-1')
    client = FakeClient()
    assert session.request_cancel()
    session.call_child(client, 'wait', object(), None)
    assert session.state == SessionState.CANCELED
    assert session.is_terminal
    assert fake_goal.canceled_calls == 1
    assert workflow.cancel_results == 1
    assert client.sent == []


def test_finish_cancel_closes_llm_waiting_session(fake_goal):
    """A planner waiting for an LLM can finish a pending cancel."""
    session = GoalSession(fake_goal, FakeWorkflow(), ExecuteSkillSeq.Result, 'run-1')
    assert session.request_cancel()
    assert not session.is_terminal
    assert session.finish_cancel()
    assert session.state == SessionState.CANCELED
    assert fake_goal.canceled_calls == 1


def test_call_child_reports_unavailable_server(fake_goal):
    """Do not send a child goal when its action server is absent."""
    workflow = FakeWorkflow()
    session = GoalSession(fake_goal, workflow, ExecuteSkillSeq.Result, 'run-1')
    client = FakeClient(ready=False)
    session.call_child(client, 'wait', object(), None)
    assert len(workflow.outcomes) == 1
    assert 'unavailable' in workflow.outcomes[0].error
    assert client.sent == []


def test_supervised_server_stops_only_matching_session():
    """Watchdog stop cancels the active session only for matching IDs."""
    server = SupervisedActionServer.__new__(SupervisedActionServer)
    server.session = FakeSession()
    message = SafetyStopRequest()
    message.run_id = 'run-1'
    message.goal_id = 'goal-1'
    server._on_stop_request(message)
    assert server.session.cancel_requests == 1

    other = SafetyStopRequest()
    other.run_id = 'run-1'
    other.goal_id = 'other'
    server._on_stop_request(other)
    assert server.session.cancel_requests == 1


def test_watchdog_alarm_latches_and_reset_releases_it():
    """The supervisor blocks on alarm and accepts the reset status."""
    server = SupervisedActionServer.__new__(SupervisedActionServer)
    server.watchdog_alarm = False
    alarm = WatchdogStatus()
    alarm.state = 'alarm'
    server._on_watchdog_status(alarm)
    assert server.watchdog_alarm
    reset = WatchdogStatus()
    reset.state = 'startup'
    server._on_watchdog_status(reset)
    assert not server.watchdog_alarm


def test_alarm_rejects_new_goal():
    """An alarm-latched server aborts a new goal without starting a workflow."""
    server = SupervisedActionServer.__new__(SupervisedActionServer)
    server.node = FakeNode()
    server._result_type = ExecuteSkillSeq.Result
    server.watchdog_alarm = True
    server.session = None
    server._workflow_factory = lambda *args: None
    goal = FakeGoalHandle()
    result = asyncio.run(server._execute_cb(goal))
    assert not result.success
    assert 'watchdog alarm' in result.failed_reason
    assert goal.abort_calls == 1


def test_busy_server_rejects_new_goal():
    """A non-terminal session causes the next goal to be rejected as busy."""
    server = SupervisedActionServer.__new__(SupervisedActionServer)
    server.node = FakeNode()
    server._result_type = ExecuteSkillSeq.Result
    server.watchdog_alarm = False
    server.session = FakeSession()
    server._workflow_factory = lambda *args: None
    goal = FakeGoalHandle()
    result = asyncio.run(server._execute_cb(goal))
    assert not result.success
    assert 'busy' in result.failed_reason
    assert goal.abort_calls == 1


def test_cancel_callback_accepts_matching_session():
    """The action-server cancel callback forwards matching cancels."""
    server = SupervisedActionServer.__new__(SupervisedActionServer)
    server.node = FakeNode()
    goal = FakeGoalHandle()
    server.session = FakeSession(
        goal_id=str(uuid.UUID(bytes=goal.goal_id.uuid))
    )
    assert server._cancel_cb(goal) == CancelResponse.ACCEPT
    assert server.session.cancel_requests == 1
    other = FakeGoalHandle(run_id='other-run')
    assert server._cancel_cb(other) == CancelResponse.REJECT
