"""Unit tests for executor sequence progression and goal construction."""

from types import SimpleNamespace

from biadapt_orchestrator.executor_node import ExecutorNode

from biadapt_skill.action import Wait

import pytest


class FakeWorldState:
    """Minimal world-state double exposing the availability check."""

    def __init__(self, available):
        """Store the fake availability set."""
        self.available = set(available)

    def check_skill_avaiable(self, skill):
        """Return whether the skill is in the fake available set."""
        return skill in self.available


class FakeSkillManager:
    """Minimal skill-manager double for sequence tests."""

    def __init__(self, preconditions=True):
        """Store the fake precondition result."""
        self.preconditions = preconditions
        self.updated = []

    def check_preconditions(self, skill_name):
        """Return the configured precondition result."""
        if self.preconditions:
            return True, ''
        return False, 'preconditions not ready'

    def update_effect(self, skill_name):
        """Record applied skill effects."""
        self.updated.append(skill_name)


class FakeGoalHandle:
    """Minimal goal-handle double exposing cancel state."""

    def __init__(self, cancel_requested=False):
        """Store the fake cancel flag."""
        self.is_cancel_requested = cancel_requested


def step(name, params_json='{}'):
    """Create a lightweight SkillStep-like object."""
    return SimpleNamespace(skill_name=name, params_json=params_json)


def make_executor(steps, available=None, preconditions=True, cancel=False):
    """Create an executor with event-recording method doubles."""
    executor = ExecutorNode.__new__(ExecutorNode)
    executor.steps_ = steps
    executor.index_ = 0
    executor.run_id_ = 'test-run'
    executor.goal_id_ = 'test-goal'
    executor.goal_handle_ = FakeGoalHandle(cancel) if cancel else None
    executor.world_state_manage = FakeWorldState(
        available if available is not None else {s.skill_name for s in steps}
    )
    executor.skill_manage = FakeSkillManager(preconditions)
    executor.events = []

    executor._succeed = lambda: executor.events.append(
        ('succeed', executor.index_)
    )
    executor._abort = lambda reason: executor.events.append(
        ('abort', reason, executor.index_)
    )
    executor._call_skill = lambda name, params: executor.events.append(
        ('call', name, params, executor.index_)
    )
    executor._feedback = lambda: executor.events.append(
        ('feedback', executor.index_)
    )
    executor._on_canceled = lambda: executor.events.append(
        ('canceled', executor.index_)
    )
    return executor


def test_empty_sequence_succeeds():
    """An empty sequence completes without calling a skill."""
    executor = make_executor([])
    executor._run_next()
    assert executor.events == [('succeed', 0)]


def test_sequence_calls_each_step_and_succeeds():
    """A two-step sequence applies effects and ends in success."""
    executor = make_executor([step('wait'), step('dual_arm_pick')])
    executor._run_next()
    assert executor.events[0] == ('call', 'wait', '{}', 0)

    executor._on_skill_done()
    assert executor.events[2] == ('call', 'dual_arm_pick', '{}', 1)
    assert executor.skill_manage.updated == ['wait']

    executor._on_skill_done()
    assert executor.skill_manage.updated == ['wait', 'dual_arm_pick']
    assert executor.events[-1] == ('succeed', 2)


def test_unavailable_skill_aborts():
    """A step outside the registry aborts the sequence."""
    executor = make_executor([step('wait')], available=set())
    executor._run_next()
    assert executor.events[0][0] == 'abort'
    assert 'not support skill name' in executor.events[0][1]


def test_failed_precondition_aborts():
    """A failed precondition aborts before the skill call."""
    executor = make_executor([step('wait')], preconditions=False)
    executor._run_next()
    assert executor.events[0][0] == 'abort'
    assert executor.events[0][1] == 'preconditions not ready'


def test_cancel_request_stops_sequence():
    """A cancel request stops the sequence at the current step."""
    executor = make_executor([step('wait')], cancel=True)
    executor._run_next()
    assert executor.events == [('canceled', 0)]


def test_build_goal_accepts_known_param():
    """Convert known JSON params and context IDs into goal fields."""
    executor = ExecutorNode.__new__(ExecutorNode)
    executor.run_id_ = 'test-run'
    executor.goal_id_ = 'test-goal'
    executor.index_ = 0
    executor.skill_manage = SimpleNamespace(action_types={'wait': Wait})
    goal = executor._build_goal('wait', '{"duration": 1.5}')
    assert goal.duration == pytest.approx(1.5)
    assert goal.run_id == 'test-run'
    assert goal.step_id == 0


def test_build_goal_rejects_unknown_param():
    """Reject a goal field that the action does not define."""
    executor = ExecutorNode.__new__(ExecutorNode)
    executor.run_id_ = 'test-run'
    executor.goal_id_ = 'test-goal'
    executor.index_ = 0
    executor.skill_manage = SimpleNamespace(action_types={'wait': Wait})
    with pytest.raises(ValueError, match='unknown field'):
        executor._build_goal('wait', '{"unknown": 1}')
