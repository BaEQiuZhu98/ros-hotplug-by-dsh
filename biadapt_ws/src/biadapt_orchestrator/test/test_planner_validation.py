"""Unit tests for planner schema and step validation."""

import json
from types import SimpleNamespace

from biadapt_orchestrator.planner_node import (
    PLAN_SCHEMA,
    PlannerErr,
    PlannerNode,
)
from biadapt_orchestrator.skill_manage import SkillManage

import pytest


@pytest.fixture
def planner(contracts):
    """Build a planner validator with lightweight world-state stubs."""
    manager = SkillManage.__new__(SkillManage)
    manager.contracts = contracts
    conditions = set()
    for contract in contracts.values():
        conditions.update(contract.preconditions)
    manager.preconditions_func_maps = {
        condition: (lambda _condition: True) for condition in conditions
    }

    world = SimpleNamespace(available_skills_=set(contracts))
    node = PlannerNode.__new__(PlannerNode)
    node.skill_manage_ = manager
    node.world_state_manage_ = world
    return node


def test_plan_schema_requires_steps():
    """Require a steps array whose entries have skill_name and params."""
    assert PLAN_SCHEMA['required'] == ['steps']
    item = PLAN_SCHEMA['properties']['steps']['items']
    assert item['required'] == ['skill_name', 'params']


def test_validate_valid_steps(planner):
    """Accept a sequence that satisfies the current contracts."""
    raw_steps = [
        {'skill_name': 'wait', 'params': {'duration': 1.0}},
        {'skill_name': 'dual_arm_pick', 'params': {'object': 'cube'}},
    ]
    assert planner._validate_steps(raw_steps) == raw_steps


def test_validate_rejects_unavailable_skill(planner):
    """Reject a skill that is missing from the available set."""
    planner.world_state_manage_.available_skills_.remove('wait')
    with pytest.raises(PlannerErr, match='unavailable'):
        planner._validate_steps([{'skill_name': 'wait', 'params': {}}])


def test_validate_rejects_invalid_params(planner):
    """Reject a step whose parameters violate its schema."""
    with pytest.raises(PlannerErr, match='max'):
        planner._validate_steps(
            [{'skill_name': 'wait', 'params': {'duration': 11.0}}]
        )


def test_validate_rejects_failed_precondition(planner):
    """Reject a step when its precondition check fails."""
    planner.skill_manage_.preconditions_func_maps[
        'target_object_reachable'
    ] = lambda _condition: False
    with pytest.raises(PlannerErr, match='preconditions'):
        planner._validate_steps(
            [{'skill_name': 'dual_arm_pick', 'params': {'object': 'cube'}}]
        )


def test_validate_rejects_missing_skill_name(planner):
    """Reject a malformed step that has no skill_name."""
    with pytest.raises(PlannerErr, match='unavailable'):
        planner._validate_steps([{'params': {}}])


def test_to_skill_steps_encodes_params():
    """Serialize step parameters into params_json."""
    node = PlannerNode.__new__(PlannerNode)
    steps = node._to_skill_steps(
        [{'skill_name': 'wait', 'params': {'duration': 1.5}}]
    )
    assert len(steps) == 1
    assert steps[0].skill_name == 'wait'
    assert json.loads(steps[0].params_json) == {'duration': 1.5}
