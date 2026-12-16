"""Guard the correlation fields exposed by the action interfaces."""

from biadapt_skill.action import (
    DualArmPick,
    DualArmRelease,
    DualArmReset,
    DualArmVertical,
    ExecuteSkillSeq,
    NavigateToPose,
    PlanAndExecute,
    SingleArmPick,
    Wait,
)
from biadapt_skill.msg import SkillResult

SKILL_ACTIONS = [
    DualArmPick,
    DualArmRelease,
    DualArmReset,
    DualArmVertical,
    NavigateToPose,
    SingleArmPick,
    Wait,
]


def test_skill_actions_declare_context_fields():
    """Every skill goal, feedback and nested result declares the IDs."""
    result_fields = set(SkillResult.get_fields_and_field_types())
    assert {'run_id', 'goal_id', 'step_id'} <= result_fields

    for action in SKILL_ACTIONS:
        goal_fields = set(action.Goal.get_fields_and_field_types())
        feedback_fields = set(action.Feedback.get_fields_and_field_types())
        assert {'run_id', 'step_id'} <= goal_fields
        assert {'run_id', 'goal_id', 'step_id'} <= feedback_fields


def test_orchestrator_actions_declare_context_fields():
    """Sequence and planner actions expose IDs at every phase."""
    for action in (ExecuteSkillSeq, PlanAndExecute):
        goal_fields = set(action.Goal.get_fields_and_field_types())
        feedback_fields = set(action.Feedback.get_fields_and_field_types())
        result_fields = set(action.Result.get_fields_and_field_types())
        assert 'run_id' in goal_fields
        assert {'run_id', 'goal_id', 'step_id'} <= feedback_fields
        assert {'run_id', 'goal_id', 'step_id'} <= result_fields
