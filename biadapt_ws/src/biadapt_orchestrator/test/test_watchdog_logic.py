"""Pure-logic tests for the watchdog state machine."""

from __future__ import annotations

from biadapt_orchestrator.watchdog_logic import (
    HeartbeatView,
    WatchdogConfig,
    WatchdogLogic,
)
import pytest


def make_logic(**overrides):
    """Build a configured watchdog with a short startup grace."""
    config = WatchdogConfig(
        heartbeat_timeout_s=0.5,
        startup_grace_s=0.1,
        sequence_timeout_s=10.0,
        cancel_timeout_s=0.5,
        llm_timeout_s=1.0,
        skill_deadlines={'dual_arm_pick': 2.0, 'wait': 0.0},
    )
    for key, value in overrides.items():
        setattr(config, key, value)
    return WatchdogLogic(config, now=0.0)


def heartbeat(now, **overrides):
    """Create an active executor heartbeat."""
    values = {
        'node_name': 'skill_executor',
        'active': True,
        'run_id': 'run-1',
        'goal_id': 'goal-1',
        'step_id': 0,
        'step_token': 'run-1:goal-1:0:0',
        'state': 'running',
        'phase': 'executing',
        'current_skill': 'wait',
        'requested_duration_s': 0.5,
        'last_seen': now,
    }
    values.update(overrides)
    return HeartbeatView(**values)


def test_startup_grace_and_idle_are_healthy():
    """Startup grace and an idle watchdog do not alarm."""
    logic = make_logic()
    startup = logic.evaluate(0.05, {}, True, True, True, True)
    assert startup.state == 'startup'
    assert startup.healthy
    idle = logic.evaluate(0.2, {}, True, True, True, True)
    assert idle.state == 'idle'
    assert idle.healthy


def test_heartbeat_loss_alarms_once():
    """A stale active heartbeat alarms once, then remains latched."""
    logic = make_logic()
    hb = heartbeat(0.2)
    first = logic.evaluate(2.0, {'skill_executor': hb}, True, True, True, True)
    assert 'EXECUTOR_HEARTBEAT_LOST' in first.reasons
    assert first.stop_requested
    second = logic.evaluate(2.1, {'skill_executor': hb}, True, True, True, True)
    assert second.state == 'alarm'
    assert not second.stop_requested


def test_result_timeout_alarms_and_token_change_resets():
    """A stable token times out; a new token resets the local timer."""
    logic = make_logic()
    hb = heartbeat(0.2, current_skill='dual_arm_pick')
    assert logic.evaluate(0.3, {'skill_executor': hb}, True, True, True, True).state == 'ok'
    hb.last_seen = 2.4
    timeout = logic.evaluate(2.4, {'skill_executor': hb}, True, True, True, True)
    assert 'RESULT_TIMEOUT' in timeout.reasons

    fresh = make_logic()
    hb1 = heartbeat(0.2, current_skill='dual_arm_pick', step_token='t1')
    hb1.last_seen = 1.5
    assert fresh.evaluate(1.5, {'skill_executor': hb1}, True, True, True, True).state == 'ok'
    hb2 = heartbeat(1.5, current_skill='dual_arm_pick', step_token='t2')
    assert fresh.evaluate(1.6, {'skill_executor': hb2}, True, True, True, True).state == 'ok'


def test_sequence_timeout():
    """A long run without a new run ID triggers the sequence limit."""
    logic = make_logic(sequence_timeout_s=1.0)
    hb = heartbeat(0.2, phase='executing', current_skill='wait', step_token='')
    assert logic.evaluate(0.3, {'skill_executor': hb}, True, True, True, True).state == 'ok'
    hb.last_seen = 1.5
    result = logic.evaluate(1.5, {'skill_executor': hb}, True, True, True, True)
    assert 'SEQUENCE_TIMEOUT' in result.reasons


def test_cancel_timeout():
    """A heartbeat stuck in canceling exceeds the cancel grace."""
    logic = make_logic()
    hb = heartbeat(0.2, state='canceling')
    assert logic.evaluate(0.2, {'skill_executor': hb}, True, True, True, True).state == 'ok'
    hb.last_seen = 1.0
    result = logic.evaluate(1.0, {'skill_executor': hb}, True, True, True, True)
    assert 'CANCEL_TIMEOUT' in result.reasons


@pytest.mark.parametrize(
    'controller_active, query_ok, joints_fresh, tf_ok, reason',
    [
        (False, True, True, True, 'CONTROLLER_NOT_ACTIVE'),
        (True, False, True, True, 'CONTROLLER_QUERY_FAILED'),
        (True, True, False, True, 'JOINT_STATES_STALE'),
        (True, True, True, False, 'TF_STALE'),
    ],
)
def test_data_and_controller_alarms(controller_active, query_ok, joints_fresh, tf_ok, reason):
    """Each controller or freshness failure produces its own reason."""
    logic = make_logic()
    result = logic.evaluate(
        0.2,
        {},
        controller_active,
        query_ok,
        joints_fresh,
        tf_ok,
    )
    assert result.state == 'alarm'
    assert reason in result.reasons


def test_alarm_is_latched_until_reset():
    """Recovery alone does not clear a latched alarm."""
    logic = make_logic()
    alarm = logic.evaluate(0.2, {}, False, True, True, True)
    assert alarm.state == 'alarm'
    still = logic.evaluate(0.3, {}, True, True, True, True)
    assert still.state == 'alarm'
    logic.reset(1.0)
    after_reset = logic.evaluate(1.2, {}, True, True, True, True)
    assert after_reset.state == 'idle'


def test_old_run_heartbeat_does_not_replace_current_run():
    """An old or competing run ID is ignored while the current run is active."""
    logic = make_logic()
    current = heartbeat(0.2, run_id='run-1', step_token='run-1:goal-1:0:0')
    other = heartbeat(
        0.3,
        node_name='planning_llm',
        run_id='run-2',
        goal_id='goal-2',
        phase='planning',
        current_skill='',
        step_token='run-2:goal-2:0:0',
    )
    logic.evaluate(0.2, {'skill_executor': current}, True, True, True, True)
    result = logic.evaluate(
        0.3,
        {'skill_executor': current, 'planning_llm': other},
        True,
        True,
        True,
        True,
    )
    assert result.run_id == 'run-1'
