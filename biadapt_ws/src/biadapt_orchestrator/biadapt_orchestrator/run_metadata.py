"""Helpers for run, goal and step correlation metadata."""

import uuid


def goal_id_to_string(goal_handle):
    """Return the RFC-4122 goal id string for a ROS action goal handle."""
    try:
        return str(uuid.UUID(bytes=bytes(goal_handle.goal_id.uuid)))
    except (AttributeError, TypeError, ValueError):
        return ''


def request_run_id(request_run_id, node):
    """Prefer the goal run_id, falling back to the node parameter."""
    value = request_run_id or node.get_parameter('run_id').value
    return str(value or '')


def fill_result_metadata(result, run_id, goal_id, step_id):
    """Populate the correlation fields on an action result."""
    result.run_id = run_id
    result.goal_id = goal_id
    result.step_id = int(step_id)


def log_context(run_id, goal_id, step_id):
    """Format correlation fields for log messages."""
    return f'[run_id={run_id}][goal_id={goal_id}][step_id={step_id}]'
