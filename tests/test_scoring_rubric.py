"""Unit tests for the versioned lead scoring rubric configuration."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.scoring import LeadCategory
from app.scoring.rubric import (
    DEFAULT_RUBRIC_VERSION,
    BudgetTargetRange,
    RubricWeights,
    ScoringRubric,
    ScoringThresholds,
    get_scoring_rubric,
)


def test_rubric_weights_and_thresholds_validation() -> None:
    """Weights must sum to 100 and thresholds must stay ordered."""
    rubric = get_scoring_rubric(DEFAULT_RUBRIC_VERSION)
    assert rubric.version == "lead_scoring_v1"
    assert rubric.weights.budget_readiness == 30
    assert rubric.weights.timeline_urgency == 25
    assert rubric.weights.requirement_clarity == 20
    assert rubric.weights.decision_authority == 15
    assert rubric.weights.purchase_intent == 10
    assert rubric.budget_ranges == {}

    with pytest.raises(ValidationError):
        RubricWeights(budget_readiness=40)

    with pytest.raises(ValidationError):
        ScoringThresholds(hot_min=30, warm_min=50)

    with pytest.raises(ValueError):
        get_scoring_rubric("nonexistent_rubric_v99")


def test_rubric_classification_boundaries() -> None:
    """Score boundaries map deterministically to HOT, WARM, and COLD."""
    rubric = ScoringRubric()
    assert rubric.classify(100) == LeadCategory.HOT
    assert rubric.classify(75) == LeadCategory.HOT
    assert rubric.classify(74) == LeadCategory.WARM
    assert rubric.classify(40) == LeadCategory.WARM
    assert rubric.classify(39) == LeadCategory.COLD
    assert rubric.classify(0) == LeadCategory.COLD


def test_rubric_budget_range_lookup() -> None:
    """Budget target ranges match by service category or fallback default."""
    rubric = get_scoring_rubric(
        budget_ranges={
            "conversational_ai": BudgetTargetRange(
                min_amount=Decimal("100000"),
                max_amount=Decimal("500000"),
            ),
            "default": BudgetTargetRange(min_amount=Decimal("50000")),
        }
    )
    matched = rubric.resolve_budget_range("Conversational AI")
    assert matched is not None
    assert matched.min_amount == Decimal("100000")

    fallback = rubric.resolve_budget_range("Other Service")
    assert fallback is not None
    assert fallback.min_amount == Decimal("50000")
