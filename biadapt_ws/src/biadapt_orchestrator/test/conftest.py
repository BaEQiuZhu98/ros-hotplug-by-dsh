"""Shared fixtures for the orchestrator unit tests."""

from biadapt_orchestrator.contract_loader import load_contracts
from biadapt_orchestrator.skill_manage import SkillManage

import pytest


@pytest.fixture
def contracts():
    """Load the real skill contracts without an internal prefix."""
    return load_contracts('')


@pytest.fixture
def prefixed_contracts():
    """Load the real skill contracts with the formal internal prefix."""
    return load_contracts('/biadapt_internal')


@pytest.fixture
def skill_manager(contracts):
    """Build a SkillManage object without starting a ROS node."""
    manager = SkillManage.__new__(SkillManage)
    manager.contracts = contracts
    return manager
