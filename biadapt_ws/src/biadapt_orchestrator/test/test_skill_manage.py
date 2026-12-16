"""Unit tests for skill parameter validation."""

import pytest


@pytest.mark.parametrize(
    'skill_name, params',
    [
        ('wait', {'duration': 0.0}),
        ('wait', {'duration': 2.5}),
        ('wait', {'duration': 10.0}),
        ('dual_arm_pick', {'object': 'cube'}),
        ('dual_arm_vertical', {'direction': 'up'}),
        ('dual_arm_release', {}),
    ],
)
def test_valid_params(skill_manager, skill_name, params):
    """Accept valid enum, range and empty-parameter cases."""
    ok, reason = skill_manager.check_skill_params(skill_name, params)
    assert ok, reason
    assert reason == ''


@pytest.mark.parametrize(
    'skill_name, params, expected_reason',
    [
        ('wait', {}, 'missing param'),
        ('wait', {'duration': 11.0}, 'max'),
        ('wait', {'duration': -0.1}, 'min'),
        ('wait', {'duration': '2.5'}, 'must be number'),
        ('wait', {'duration': True}, 'must be number'),
        ('wait', {'duration': 1.0, 'extra': 1}, 'unknown params'),
        ('dual_arm_pick', {'object': 'composite'}, 'not in'),
        ('dual_arm_vertical', {'direction': 'left'}, 'not in'),
    ],
)
def test_invalid_params(skill_manager, skill_name, params, expected_reason):
    """Reject missing, extra, out-of-range and wrongly typed params."""
    ok, reason = skill_manager.check_skill_params(skill_name, params)
    assert not ok
    assert expected_reason in reason


def test_invalid_params_type(skill_manager):
    """Require the params value to be a mapping."""
    ok, reason = skill_manager.check_skill_params('wait', ['duration', 1.0])
    assert not ok
    assert reason == 'params must be an object'
