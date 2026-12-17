"""Versioned, configurable lead scoring rubric definitions."""

from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.schemas.scoring import LeadCategory

DEFAULT_RUBRIC_VERSION = "lead_scoring_v1"


class BudgetTargetRange(BaseModel):
    """Optional configured service-category budget bounds (never hardcoded by default)."""

    min_amount: Decimal = Field(..., ge=0)
    max_amount: Decimal | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_bounds(self) -> "BudgetTargetRange":
        if self.max_amount is not None and self.max_amount < self.min_amount:
            raise ValueError("max_amount must be greater than or equal to min_amount.")
        return self


class RubricWeights(BaseModel):
    """Maximum point allocations across the five independent scoring signals."""

    budget_readiness: int = 30
    timeline_urgency: int = 25
    requirement_clarity: int = 20
    decision_authority: int = 15
    purchase_intent: int = 10

    @model_validator(mode="after")
    def validate_total_100(self) -> "RubricWeights":
        total = (
            self.budget_readiness
            + self.timeline_urgency
            + self.requirement_clarity
            + self.decision_authority
            + self.purchase_intent
        )
        if total != 100:
            raise ValueError(f"Rubric signal maximums must sum to 100 (got {total}).")
        return self


class ScoringThresholds(BaseModel):
    """Score classification boundaries for Hot, Warm, and Cold categories."""

    hot_min: int = Field(default=75, ge=0, le=100)
    warm_min: int = Field(default=40, ge=0, le=100)
    cold_min: int = Field(default=0, ge=0, le=100)

    @model_validator(mode="after")
    def validate_descending(self) -> "ScoringThresholds":
        if not (self.cold_min <= self.warm_min <= self.hot_min <= 100):
            raise ValueError("Thresholds must satisfy cold_min <= warm_min <= hot_min <= 100.")
        return self


class ScoringRubric(BaseModel):
    """Complete versioned scoring rubric configuration."""

    version: str = DEFAULT_RUBRIC_VERSION
    weights: RubricWeights = Field(default_factory=RubricWeights)
    thresholds: ScoringThresholds = Field(default_factory=ScoringThresholds)
    budget_ranges: dict[str, BudgetTargetRange] = Field(default_factory=dict)
    assumptions: list[str] = Field(
        default_factory=lambda: [
            "Initial rubric thresholds (HOT >= 75, WARM 40-74, COLD 0-39) are "
            "product assumptions, not externally validated Prewise commercial criteria.",
            "When service-category target price ranges are not configured, a known "
            "budget scores 20/30 as budget availability rather than proven commercial fit.",
            "Unknown fields are scored conservatively without inferring unstated budget "
            "or decision-maker authority.",
        ]
    )

    def classify(self, score: int) -> LeadCategory:
        """Map a bounded integer score (0..100) to HOT, WARM, or COLD."""
        if score >= self.thresholds.hot_min:
            return LeadCategory.HOT
        if score >= self.thresholds.warm_min:
            return LeadCategory.WARM
        return LeadCategory.COLD

    def resolve_budget_range(
        self, service_category: str | None
    ) -> BudgetTargetRange | None:
        """Look up an optional configured budget target range for a service category."""
        if not self.budget_ranges:
            return None
        if service_category:
            normalized_key = service_category.strip().lower().replace(" ", "_")
            if normalized_key in self.budget_ranges:
                return self.budget_ranges[normalized_key]
            if service_category.strip().lower() in self.budget_ranges:
                return self.budget_ranges[service_category.strip().lower()]
        return self.budget_ranges.get("default")


def get_scoring_rubric(
    version: str = DEFAULT_RUBRIC_VERSION,
    *,
    budget_ranges: dict[str, BudgetTargetRange] | None = None,
) -> ScoringRubric:
    """Return the configured ScoringRubric instance for the requested version."""
    if version != DEFAULT_RUBRIC_VERSION:
        raise ValueError(f"Unsupported scoring rubric version '{version}'.")
    return ScoringRubric(
        version=version,
        budget_ranges=budget_ranges or {},
    )
