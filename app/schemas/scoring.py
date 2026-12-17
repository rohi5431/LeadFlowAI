"""Pydantic v2 schemas for deterministic lead scoring and API responses."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class LeadCategory(StrEnum):
    """Deterministic commercial lead classification."""

    HOT = "hot"
    WARM = "warm"
    COLD = "cold"


class SignalScore(BaseModel):
    """Individual weighted scoring dimension breakdown."""

    points: int = Field(..., ge=0)
    maximum: int = Field(..., gt=0)
    reason: str = Field(..., min_length=1)


class ScoringSignals(BaseModel):
    """All five independent signals comprising the 100-point rubric."""

    budget_readiness: SignalScore
    timeline_urgency: SignalScore
    requirement_clarity: SignalScore
    decision_authority: SignalScore
    purchase_intent: SignalScore


class ScoreComputationResult(BaseModel):
    """Complete deterministic output produced by LeadScoringEngine."""

    numerical_score: int = Field(..., ge=0, le=100)
    category: LeadCategory
    reason: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    confidence_explanation: str
    confidence_factors: dict[str, Any]
    signals: ScoringSignals
    rubric_version: str


class ScoreLeadRequest(BaseModel):
    """Optional request body to score a specific Qualification snapshot."""

    qualification_id: int | None = Field(default=None, ge=1)


class LeadScoreResponse(BaseModel):
    """API response returned after scoring a lead."""

    id: int
    lead_id: int
    qualification_id: int | None
    numerical_score: int
    category: LeadCategory
    reason: str | None
    confidence: float | None
    signals: dict[str, Any]
    rubric_version: str | None
    is_duplicate_score: bool = False
    created_at: datetime


class LeadScoreSummary(BaseModel):
    """Summary entry for a lead's historical score list."""

    id: int
    lead_id: int
    qualification_id: int | None
    numerical_score: int
    category: str
    reason: str | None
    confidence: float | None
    rubric_version: str | None
    created_at: datetime


class LeadScoreHistoryResponse(BaseModel):
    """Chronological score history for a lead."""

    lead_id: int
    items: list[LeadScoreSummary]


class LeadScoreDetailResponse(BaseModel):
    """Detailed score snapshot including individual signal breakdown."""

    id: int
    lead_id: int
    qualification_id: int | None
    numerical_score: int
    category: str
    reason: str | None
    confidence: float | None
    signals: dict[str, Any]
    rubric_version: str | None
    created_at: datetime
