"""Unit tests for run, goal and step correlation helpers."""

from types import SimpleNamespace
import uuid

from biadapt_orchestrator.run_metadata import (
    fill_result_metadata,
    goal_id_to_string,
    request_run_id,
)


class FakeGoalHandle:
    """Expose the native goal id message used by the helpers."""

    def __init__(self, raw_uuid):
        """Store the raw 16-byte UUID."""
        self.goal_id = SimpleNamespace(uuid=raw_uuid)


class FakeNode:
    """Expose only the run_id parameter used by request_run_id."""

    def __init__(self, run_id):
        """Store the fallback run id."""
        self.value = run_id

    def get_parameter(self, name):
        """Return a parameter-like object."""
        return SimpleNamespace(value=self.value)


def test_goal_id_to_string_matches_rfc4122():
    """Format a native goal UUID as the same string ROS uses."""
    raw = bytes(range(16))
    goal_handle = FakeGoalHandle(list(raw))
    assert goal_id_to_string(goal_handle) == str(uuid.UUID(bytes=raw))


def test_request_run_id_prefers_goal_value():
    """Prefer the goal run_id, otherwise use the node parameter."""
    node = FakeNode('fallback')
    assert request_run_id('goal-run', node) == 'goal-run'
    assert request_run_id('', node) == 'fallback'


def test_fill_result_metadata_sets_fields():
    """Populate the correlation fields on a generic action result."""
    result = SimpleNamespace()
    fill_result_metadata(result, 'run-1', 'goal-1', 3)
    assert result.run_id == 'run-1'
    assert result.goal_id == 'goal-1'
    assert result.step_id == 3
