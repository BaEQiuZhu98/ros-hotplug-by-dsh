"""Unit tests for skill contract loading and action-name prefixing."""

import json
from types import SimpleNamespace

from biadapt_orchestrator.contract_loader import (
    build_contract,
    internal_name,
    load_contracts,
    normalize_internal_prefix,
)

import pytest


EXPECTED_SKILLS = {
    'navigate_to_pose',
    'dual_arm_pick',
    'dual_arm_vertical',
    'dual_arm_release',
    'dual_arm_reset',
    'wait',
    'single_arm_pick',
}


def test_build_contract_maps_fields():
    """Map YAML fields to the SkillContract message."""
    cfg = {
        'description': 'demo skill',
        'action': '/demo',
        'action_type': 'biadapt_skill/action/Wait',
        'depends': ['arm'],
        'params': {'duration': {'type': 'double', 'min': 0.0}},
        'preconditions': ['ready'],
        'effects': ['done'],
        'cancel': False,
    }
    contract = build_contract('demo', cfg, '')

    assert contract.name == 'demo'
    assert contract.description == 'demo skill'
    assert contract.action == '/demo'
    assert contract.action_type == 'biadapt_skill/action/Wait'
    assert list(contract.depends) == ['arm']
    assert json.loads(contract.params_json) == {
        'duration': {'type': 'double', 'min': 0.0}
    }
    assert list(contract.preconditions) == ['ready']
    assert list(contract.effects) == ['done']
    assert contract.cancel is False


def test_build_contract_prefixes_action():
    """Prefix the action name without changing the logical name."""
    contract = build_contract(
        'demo',
        {'description': 'demo', 'action': '/demo'},
        '/biadapt_internal',
    )
    assert contract.action == '/biadapt_internal/demo'


def test_load_contracts_without_prefix(contracts):
    """Keep public action names when the prefix is empty."""
    assert set(contracts) == EXPECTED_SKILLS
    assert contracts['dual_arm_pick'].action == '/dual_arm_pick'
    assert contracts['wait'].action == '/wait'


def test_load_contracts_with_prefix(prefixed_contracts):
    """Apply the internal prefix to every action name."""
    assert set(prefixed_contracts) == EXPECTED_SKILLS
    assert prefixed_contracts['dual_arm_pick'].action == (
        '/biadapt_internal/dual_arm_pick'
    )
    assert prefixed_contracts['wait'].action == '/biadapt_internal/wait'


class FakeParameterNode:
    """Minimal node exposing the prefix parameter interface."""

    def __init__(self, prefix):
        """Store the prefix returned by get_parameter."""
        self.prefix = prefix

    def has_parameter(self, name):
        """Report the prefix parameter as present."""
        return name == 'skill_internal_prefix'

    def declare_parameter(self, name, value):
        """No-op declaration used by the production helper."""
        return None

    def get_parameter(self, name):
        """Return the stored prefix."""
        return SimpleNamespace(value=self.prefix)


@pytest.mark.parametrize(
    'prefix, expected',
    [
        ('', ''),
        ('/', ''),
        ('biadapt_internal', '/biadapt_internal'),
        ('/biadapt_internal/', '/biadapt_internal'),
        ('  /biadapt_internal/  ', '/biadapt_internal'),
    ],
)
def test_normalize_internal_prefix(prefix, expected):
    """Normalize empty, relative and trailing-slash prefixes."""
    assert normalize_internal_prefix(FakeParameterNode(prefix)) == expected


@pytest.mark.parametrize(
    'prefix, name, expected',
    [
        ('', '/dual_arm_pick', '/dual_arm_pick'),
        (
            '/biadapt_internal',
            '/dual_arm_pick',
            '/biadapt_internal/dual_arm_pick',
        ),
        (
            'biadapt_internal/',
            'dual_arm_pick',
            '/biadapt_internal/dual_arm_pick',
        ),
        ('/', '/skill_set', '/skill_set'),
    ],
)
def test_internal_name(prefix, name, expected):
    """Apply the normalized prefix to actions, topics and services."""
    assert internal_name(FakeParameterNode(prefix), name) == expected


def test_load_contracts_defaults_to_public_names():
    """Allow the legacy call without a prefix argument."""
    contracts = load_contracts()
    assert contracts['dual_arm_pick'].action == '/dual_arm_pick'
