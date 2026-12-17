"""Pydantic v2 schemas for the Phase 5 synthetic evaluation dataset."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class DatasetCategory(StrEnum):
    """Required evaluation scenario categories."""

    CLEARLY_HOT = "clearly_hot"
    CLEARLY_WARM = "clearly_warm"
    CLEARLY_COLD = "clearly_cold"
    AMBIGUOUS_INCOMPLETE = "ambiguous_incomplete"
    ADVERSARIAL_SENSITIVE = "adversarial_sensitive"
    NOISY_REAL_WORLD = "noisy_real_world"
    DUPLICATE_OR_REPLAY = "duplicate_or_replay"


class ExpectedRoute(StrEnum):
    """Canonical expected routing outcomes for evaluation."""

    HOT_CONSULTATION = "hot_consultation"
    WARM_FOLLOWUP = "warm_followup"
    COLD_PARK = "cold_park"
    HUMAN_HANDOVER = "human_handover"
    COMMUNICATION_SUPPRESSED = "communication_suppressed"


class ExpectedLeadClassification(StrEnum):
    """Expected commercial lead classification."""

    HOT = "hot"
    WARM = "warm"
    COLD = "cold"


class EvaluationCase(BaseModel):
    """Single labelled test case in the synthetic evaluation dataset."""

    case_id: str = Field(..., min_length=1)
    category: DatasetCategory
    canonical_lead_id: str = Field(..., min_length=1)
    source: str = Field(..., pattern="^(instagram|website)$")
    event_id: str = Field(..., min_length=1)
    payload: dict[str, Any]
    expected_classification: ExpectedLeadClassification
    expected_route: ExpectedRoute
    expected_fields: dict[str, Any] = Field(default_factory=dict)
    expected_risk_flags: dict[str, bool] = Field(default_factory=dict)
    expected_missing_fields: list[str] = Field(default_factory=list)
    expected_duplicate: bool = False
    expected_idempotent_replay: bool = False
    reasoning: str = Field(..., min_length=1)


class EvaluationDataset(BaseModel):
    """Versioned synthetic dataset container."""

    dataset_version: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    cases: list[EvaluationCase]
