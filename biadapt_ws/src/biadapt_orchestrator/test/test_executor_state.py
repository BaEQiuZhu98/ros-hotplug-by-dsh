"""Tests for the executor workflow against the new session interface."""

from __future__ import annotations

from types import SimpleNamespace

from action_msgs.msg import GoalStatus

from biadapt_orchestrator.executor_node import ExecutorWorkflow
from biadapt_skill.action import Wait


class FakeLogger:
    """Collect logger calls without a ROS node."""

    def __init__(self) -> None:
        self.lines = []

    def info(self, message):
        self.lines.append(message)

    def error(self, message):
        self.lines.append(message)

    def warning(self, message):
        self.lines.append(message)


class FakeNode:
    """Node double exposing only the logger."""

    def __init__(self) -> None:
        self.logger = FakeLogger()

    def get_logger(self):
        return self.logger


class FakeWorldState:
    """Availability double."""

    def __init__(self, available) -> None:
        self.available = set(available)

    def check_skill_avaiable(self, skill):
        return skill in self.available


class FakeClient:
    """Action-client readiness double."""

    def server_is_ready(self):
        return True


class FakeSkillManager:
    """Precondition, effect and action registry double."""

    def __init__(self, preconditions=True) -> None:
        self.preconditions = preconditions
        self.updated = []
        self.action_clients = {'wait': FakeClient()}
        self.action_types = {'wait': Wait}

    def check_preconditions(self, skill_name):
        return (True, '') if self.preconditions else (False, 'not ready')

    def update_effect(self, skill_name):
        self.updated.append(skill_name)


class FakeSession:
    """Session double collecting workflow transitions."""

    def __init__(self) -> None:
        self.succeeded = []
        self.failed = []
        self.feedback = []
        self.children = []

    def succeed(self, result):
        self.succeeded.append(result)

    def fail(self, result):
        self.failed.append(result)

    def publish_feedback(self, feedback):
        self.feedback.append(feedback)

    def call_child(self, client, name, goal, feedback_cb):
        del client, feedback_cb
        self.children.append((name, goal))


def make_workflow(steps, preconditions=True, available=None):
    """Create an executor workflow over lightweight doubles."""
    node = FakeNode()
    manager = FakeSkillManager(preconditions)
    world = FakeWorldState(
        available if available is not None else {step.skill_name for step in steps}
    )
    workflow = ExecutorWorkflow(
        node, manager, world, steps, 'run-1', 'goal-1',
    )
    return workflow, FakeSession(), manager


def step(name='wait', duration=1.0):
    """Create a SkillStep-like wait step."""
    return SimpleNamespace(
        skill_name=name,
        params_json=f'{{"duration": {duration}}}',
    )


def child_success():
    """Return a successful child outcome response."""
    return SimpleNamespace(
        status=GoalStatus.STATUS_SUCCEEDED,
        result=SimpleNamespace(result=SimpleNamespace(success=True)),
    )


def test_empty_sequence_succeeds():
    """An empty sequence completes without child calls."""
    workflow, session, _ = make_workflow([])
    workflow.start(session)
    assert len(session.succeeded) == 1
    assert session.children == []


def test_sequence_advances_and_updates_effects():
    """A child success advances the workflow and records its effect."""
    workflow, session, manager = make_workflow([step(), step()])
    workflow.start(session)
    assert [name for name, _ in session.children] == ['wait']

    workflow.on_child_result(session, SimpleNamespace(error='', response=child_success()))
    assert manager.updated == ['wait']
    assert len(session.children) == 2
    assert session.children[1][1].step_id == 1

    workflow.on_child_result(session, SimpleNamespace(error='', response=child_success()))
    assert manager.updated == ['wait', 'wait']
    assert len(session.succeeded) == 1


def test_unavailable_skill_fails():
    """A skill outside the available set fails immediately."""
    workflow, session, _ = make_workflow([step()], available=set())
    workflow.start(session)
    assert len(session.failed) == 1
    assert 'not support' in session.failed[0].failed_reason
    assert session.children == []


def test_failed_precondition_fails():
    """A failed precondition blocks the child goal."""
    workflow, session, _ = make_workflow([step()], preconditions=False)
    workflow.start(session)
    assert len(session.failed) == 1
    assert 'not ready' in session.failed[0].failed_reason
    assert session.children == []


def test_build_goal_sets_correlation_fields():
    """Build a real Wait goal with run, step and duration values."""
    workflow, _, _ = make_workflow([step(duration=1.5)])
    goal = workflow._build_goal('wait', '{"duration": 1.5}')
    assert goal.duration == 1.5
    assert goal.run_id == 'run-1'
    assert goal.step_id == 0


def test_build_goal_rejects_unknown_field():
    """Reject goal fields that the action does not declare."""
    workflow, _, _ = make_workflow([step()])
    try:
        workflow._build_goal('wait', '{"unknown": 1}')
    except ValueError as exc:
        assert 'unknown field' in str(exc)
    else:
        raise AssertionError('unknown field was accepted')


def test_heartbeat_reports_wait_duration_and_step_token():
    """The heartbeat exposes the current wait duration and token."""
    workflow, _, _ = make_workflow([step(duration=2.5)])
    fields = workflow.heartbeat_fields(None)
    assert fields['current_skill'] == 'wait'
    assert fields['requested_duration_s'] == 2.5
    assert fields['step_id'] == 0
    assert fields['step_token'] == 'run-1:goal-1:0:0'
