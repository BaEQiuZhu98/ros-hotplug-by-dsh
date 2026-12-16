"""Tests for injecting a fixed LLM response into the planner."""

import json
from types import SimpleNamespace

from biadapt_orchestrator.contract_loader import load_contracts
from biadapt_orchestrator.llm.base import LLMClient
from biadapt_orchestrator.planner_node import PlannerErr, PlannerNode
from biadapt_orchestrator.skill_manage import SkillManage

import pytest


class ReplayLLMClient(LLMClient):
    """Return a fixed response and count calls without network access."""

    def __init__(self, response):
        """Store the recorded response."""
        self.response = response
        self.calls = 0
        self.last_metadata = {}

    def plan(self, messages, schema):
        """Return the recorded response and record metadata."""
        self.calls += 1
        self.last_metadata = {
            'model': 'replay-model',
            'response_id': 'replay-response',
            'request_time': '2026-12-16T00:00:00+00:00',
            'latency_ms': 0.0,
            'prompt_tokens': 10,
            'completion_tokens': 5,
            'total_tokens': 15,
            'finish_reason': 'stop',
            'temperature': 0.1,
        }
        return self.response


class RecordingLogger:
    """Collect planner log lines for assertions."""

    def __init__(self):
        """Create an empty log buffer."""
        self.lines = []

    def info(self, message):
        """Append one informational log line."""
        self.lines.append(message)


def make_planner(response):
    """Build a planner with a replay client and stubbed state."""
    contracts = load_contracts('')
    manager = SkillManage.__new__(SkillManage)
    manager.contracts = contracts
    conditions = set()
    for contract in contracts.values():
        conditions.update(contract.preconditions)
    manager.preconditions_func_maps = {
        condition: (lambda _condition: True) for condition in conditions
    }

    world = SimpleNamespace(
        available_skills_=set(contracts),
        controller_active_list_=set(),
        obj_state=0,
    )
    planner = PlannerNode.__new__(PlannerNode)
    planner.skill_manage_ = manager
    planner.world_state_manage_ = world
    planner.context_json_ = ''
    planner.run_id_ = 'test-run'
    planner.goal_id_ = 'test-goal'
    planner.cfg_ = SimpleNamespace(temperature=0.1)
    planner._logger = RecordingLogger()
    planner.llm_ = ReplayLLMClient(response)
    return planner


def test_planner_uses_recorded_response():
    """Plan from the fixed response without calling an external LLM."""
    response = {
        'steps': [
            {'skill_name': 'wait', 'params': {'duration': 1.0}},
            {'skill_name': 'dual_arm_pick', 'params': {'object': 'cube'}},
        ]
    }
    planner = make_planner(response)

    steps = planner.plan('把方块拿起来')

    assert [step.skill_name for step in steps] == ['wait', 'dual_arm_pick']
    assert json.loads(steps[1].params_json) == {'object': 'cube'}
    assert planner.llm_.calls == 1
    metadata_lines = [
        line for line in planner._logger.lines if line.startswith('LLM_METADATA ')
    ]
    assert metadata_lines
    metadata = json.loads(metadata_lines[-1].split(' ', 1)[1])
    assert metadata['model'] == 'replay-model'
    assert metadata['response_id'] == 'replay-response'
    assert metadata['run_id'] == 'test-run'
    assert metadata['goal_id'] == 'test-goal'
    assert metadata['prompt_version'] == 'plan-v1'
    assert metadata['schema_version'] == 'plan-schema-v1'
    assert metadata['temperature'] == 0.1
    assert len(metadata['prompt_hash']) == 64


def test_planner_rejects_unknown_skill():
    """Reject a response step that is not in the available skill set."""
    response = {'steps': [{'skill_name': 'not_a_skill', 'params': {}}]}
    planner = make_planner(response)
    with pytest.raises(PlannerErr, match='unavailable'):
        planner.plan('测试')
