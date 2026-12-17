"""Pure watchdog decision logic, independent of ROS."""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Mapping


@dataclass
class WatchdogConfig:
    """Detection parameters loaded from watchdog.yaml."""

    heartbeat_timeout_s: float = 0.5
    startup_grace_s: float = 5.0
    sequence_timeout_s: float = 600.0
    cancel_timeout_s: float = 5.0
    llm_timeout_s: float = 60.0
    skill_deadlines: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping) -> WatchdogConfig:
        """Build a config from the watchdog section of YAML."""
        return cls(
            heartbeat_timeout_s=float(data.get('heartbeat_timeout_s', 0.5)),
            startup_grace_s=float(data.get('startup_grace_s', 5.0)),
            sequence_timeout_s=float(data.get('sequence_timeout_s', 600.0)),
            cancel_timeout_s=float(data.get('cancel_timeout_s', 5.0)),
            llm_timeout_s=float(data.get('llm_timeout_s', 60.0)),
            skill_deadlines={
                str(name): float(value)
                for name, value in (data.get('skill_deadlines') or {}).items()
            },
        )


@dataclass
class HeartbeatView:
    """One node's latest heartbeat and its local receipt time."""

    node_name: str = ''
    active: bool = False
    run_id: str = ''
    goal_id: str = ''
    step_id: int = 0
    step_token: str = ''
    state: str = 'idle'
    phase: str = 'idle'
    current_skill: str = ''
    requested_duration_s: float = 0.0
    last_seen: float = 0.0


@dataclass
class WatchdogDecision:
    """Result of one watchdog evaluation."""

    state: str = 'startup'
    healthy: bool = True
    reasons: list[str] = field(default_factory=list)
    details: list[str] = field(default_factory=list)
    stop_requested: bool = False
    run_id: str = ''
    goal_id: str = ''
    step_id: int = 0
    reason_code: str = ''
    reason: str = ''


class WatchdogLogic:
    """Latch run-safety alarms and emit one stop request per alarm."""

    def __init__(self, config: WatchdogConfig, now: float | None = None) -> None:
        self.config = config
        self._started_at = now if now is not None else time.monotonic()
        self._state = 'startup'
        self._alarm = False
        self._stop_sent = False
        self._current_run = ''
        self._current_run_goal = ''
        self._run_started_at: float | None = None
        self._token_starts: dict[str, tuple[str, float]] = {}
        self._cancel_started_at: float | None = None
        self._alarm_reasons: list[str] = []
        self._alarm_details: list[str] = []

    @property
    def state(self) -> str:
        """Return the current state name."""
        return self._state

    @property
    def alarm(self) -> bool:
        """Return whether the alarm is latched."""
        return self._alarm

    def reset(self, now: float | None = None) -> None:
        """Clear a latched alarm and restart the startup grace period."""
        self._started_at = now if now is not None else time.monotonic()
        self._state = 'startup'
        self._alarm = False
        self._stop_sent = False
        self._current_run = ''
        self._current_run_goal = ''
        self._run_started_at = None
        self._token_starts.clear()
        self._cancel_started_at = None
        self._alarm_reasons = []
        self._alarm_details = []

    def evaluate(
        self,
        now: float,
        heartbeats: Mapping[str, HeartbeatView],
        controller_active: bool,
        controller_query_ok: bool,
        joints_fresh: bool,
        tf_ok: bool,
    ) -> WatchdogDecision:
        """Evaluate all watchdog inputs and return the current decision."""
        if self._alarm:
            return WatchdogDecision(
                state='alarm',
                healthy=False,
                reasons=list(self._alarm_reasons),
                details=list(self._alarm_details),
                run_id=self._current_run,
                goal_id=self._current_run_goal,
                reason_code=self._alarm_reasons[0] if self._alarm_reasons else '',
                reason=self._alarm_details[0] if self._alarm_details else '',
            )

        if now - self._started_at < self.config.startup_grace_s:
            self._state = 'startup'
            return WatchdogDecision(state='startup', healthy=True)

        active = {
            name: heartbeat
            for name, heartbeat in heartbeats.items()
            if heartbeat.active and heartbeat.run_id
        }
        current_active = {
            name: heartbeat
            for name, heartbeat in active.items()
            if heartbeat.run_id == self._current_run
        }

        if not self._current_run:
            if active:
                latest = max(active.values(), key=lambda heartbeat: heartbeat.last_seen)
                self._set_run(latest.run_id, now, latest.goal_id)
                current_active = {
                    name: heartbeat
                    for name, heartbeat in active.items()
                    if heartbeat.run_id == self._current_run
                }
        elif not current_active:
            current_records = [
                heartbeat for heartbeat in heartbeats.values()
                if heartbeat.run_id == self._current_run
            ]
            if not current_records or all(
                not heartbeat.active for heartbeat in current_records
            ):
                self._clear_run()
                if active:
                    latest = max(
                        active.values(), key=lambda heartbeat: heartbeat.last_seen
                    )
                    self._set_run(latest.run_id, now, latest.goal_id)
                    current_active = {
                        name: heartbeat
                        for name, heartbeat in active.items()
                        if heartbeat.run_id == self._current_run
                    }

        reasons: list[str] = []
        details: list[str] = []

        for name, heartbeat in sorted(current_active.items()):
            age = now - heartbeat.last_seen
            if age > self.config.heartbeat_timeout_s:
                reason_code = {
                    'skill_executor': 'EXECUTOR_HEARTBEAT_LOST',
                    'planning_llm': 'PLANNER_HEARTBEAT_LOST',
                }.get(name, f'{name.upper()}_HEARTBEAT_LOST')
                reasons.append(reason_code)
                details.append(
                    f'{name}: heartbeat age {age:.3f}s exceeds '
                    f'{self.config.heartbeat_timeout_s:.3f}s'
                )
            if heartbeat.state == 'canceling':
                if self._cancel_started_at is None:
                    self._cancel_started_at = now
                if now - self._cancel_started_at > self.config.cancel_timeout_s:
                    reasons.append('CANCEL_TIMEOUT')
                    details.append(
                        f'{name}: canceling for '
                        f'{now - self._cancel_started_at:.3f}s'
                    )
            else:
                self._cancel_started_at = None
            if heartbeat.step_token:
                previous = self._token_starts.get(name)
                if previous is None or previous[0] != heartbeat.step_token:
                    self._token_starts[name] = (heartbeat.step_token, now)
                    token_started = now
                else:
                    token_started = previous[1]
                deadline = self._deadline_for(heartbeat)
                if now - token_started > deadline:
                    reasons.append('RESULT_TIMEOUT')
                    details.append(
                        f'{name}: token {heartbeat.step_token} age '
                        f'{now - token_started:.3f}s exceeds {deadline:.3f}s'
                    )

        if self._current_run and self._run_started_at is not None:
            if now - self._run_started_at > self.config.sequence_timeout_s:
                reasons.append('SEQUENCE_TIMEOUT')
                details.append(
                    f'run {self._current_run} age '
                    f'{now - self._run_started_at:.3f}s exceeds '
                    f'{self.config.sequence_timeout_s:.3f}s'
                )
        if not controller_active:
            reasons.append('CONTROLLER_NOT_ACTIVE')
            details.append('one or more required controllers are not active')
        if not controller_query_ok:
            reasons.append('CONTROLLER_QUERY_FAILED')
            details.append('controller_manager list_controllers did not answer in time')
        if not joints_fresh:
            reasons.append('JOINT_STATES_STALE')
            details.append('joint_states is stale or misses required joints')
        if not tf_ok:
            reasons.append('TF_STALE')
            details.append('one or more required TF transforms are missing or stale')

        reasons = list(dict.fromkeys(reasons))
        if not reasons:
            self._state = 'ok' if self._current_run else 'idle'
            return WatchdogDecision(
                state=self._state,
                healthy=True,
                run_id=self._current_run,
                goal_id=self._current_run_goal,
            )

        self._alarm = True
        self._state = 'alarm'
        self._alarm_reasons = reasons
        self._alarm_details = details
        stop_requested = not self._stop_sent
        self._stop_sent = True
        heartbeat = self._current_heartbeat(
            current_active, heartbeats
        )
        return WatchdogDecision(
            state='alarm',
            healthy=False,
            reasons=reasons,
            details=details,
            stop_requested=stop_requested,
            run_id=self._current_run,
            goal_id=heartbeat.goal_id if heartbeat else self._current_run_goal,
            step_id=heartbeat.step_id if heartbeat else 0,
            reason_code=reasons[0],
            reason=details[0],
        )

    def _set_run(self, run_id: str, now: float, goal_id: str = '') -> None:
        self._current_run = run_id
        self._current_run_goal = goal_id
        self._run_started_at = now
        self._token_starts.clear()
        self._cancel_started_at = None

    def _clear_run(self) -> None:
        self._current_run = ''
        self._current_run_goal = ''
        self._run_started_at = None
        self._token_starts.clear()
        self._cancel_started_at = None

    def _deadline_for(self, heartbeat: HeartbeatView) -> float:
        if heartbeat.phase == 'planning':
            return self.config.llm_timeout_s
        if heartbeat.current_skill == 'wait':
            return heartbeat.requested_duration_s + 2.0
        if heartbeat.current_skill:
            return self.config.skill_deadlines.get(
                heartbeat.current_skill, self.config.llm_timeout_s
            )
        return self.config.sequence_timeout_s

    def _current_heartbeat(
        self,
        current_active: Mapping[str, HeartbeatView],
        heartbeats: Mapping[str, HeartbeatView],
    ) -> HeartbeatView | None:
        if current_active:
            return max(current_active.values(), key=lambda hb: hb.last_seen)
        current_records = [
            heartbeat for heartbeat in heartbeats.values()
            if heartbeat.run_id == self._current_run
        ]
        if current_records:
            return max(current_records, key=lambda hb: hb.last_seen)
        return None
