"""Deterministic lead scoring engine and scoring confidence assessment."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.database.models import Lead, Qualification
from app.schemas.scoring import (
    LeadCategory,
    ScoreComputationResult,
    ScoringSignals,
    SignalScore,
)
from app.scoring.rubric import ScoringRubric, get_scoring_rubric
from app.scoring.score_explanation import build_score_explanation


@dataclass(frozen=True)
class ScoringConfidenceResult:
    """Heuristic confidence for the scoring & classification decision."""

    score: float
    classification_confidence: float
    explanation: str
    factors: dict[str, Any]
    is_calibrated_probability: bool = False


def assess_scoring_confidence(
    qualification: Qualification,
    *,
    signals: ScoringSignals,
    numerical_score: int | None = None,
    category: LeadCategory | None = None,
) -> ScoringConfidenceResult:
    """Derive separated scoring and classification decision confidence (0..1).

    Distinguishes three separate concepts (all heuristic, never calibrated probabilities):
    1. Extraction confidence: reliability of extracted facts & evidence coverage.
    2. Classification confidence: certainty of the HOT/WARM/COLD boundary decision.
    3. Scoring confidence: combined operational reliability gate for automated routing.

    Explicitly low-intent / out-of-scope enquiries backed by verified evidence keep
    reasonable COLD classification confidence even when budget/timeline are unknown,
    whereas vague/insufficient enquiries with unknown intent remain low-confidence.
    """
    fields = qualification.extracted_fields or {}
    evidence_data = qualification.evidence or {}
    telemetry = fields.get("telemetry", {})
    conflicts = fields.get("conflicts", {})

    base = (
        float(qualification.extraction_confidence)
        if qualification.extraction_confidence is not None
        else 0.50
    )
    score = base
    classification_conf = base
    notes: list[str] = [f"extraction_confidence={base:.2f}"]

    verified_items = evidence_data.get("items", [])
    rejected_items = evidence_data.get("rejected", [])
    unsupported_fields = evidence_data.get("unsupported_fields", [])
    missing_fields = list(qualification.missing_fields or [])
    verified_count = len(verified_items) if isinstance(verified_items, list) else 0

    purchase_intent = (qualification.purchase_intent or "unknown").strip().lower()
    is_explicit_cold = (
        category == LeadCategory.COLD
        and (purchase_intent == "low" or fields.get("out_of_scope") is True)
        and verified_count > 0
    )

    if isinstance(verified_items, list) and verified_count == 0:
        score -= 0.15
        classification_conf -= 0.15
        notes.append("no verified evidence items")

    critical_missing = [
        item
        for item in missing_fields
        if str(item).lower() in ("budget", "budget_amount", "timeline", "business_need")
    ]
    if len(critical_missing) >= 2 and not is_explicit_cold:
        penalty = (
            0.08
            if signals.requirement_clarity.points >= 12 and purchase_intent != "unknown"
            else 0.12
        )
        score -= penalty
        notes.append(f"{len(critical_missing)} critical fields missing")

    if isinstance(conflicts, dict) and len(conflicts) > 0:
        score -= 0.20
        classification_conf -= 0.20
        notes.append("conflicting source values")

    if (isinstance(rejected_items, list) and len(rejected_items) > 0) or (
        isinstance(unsupported_fields, list) and len(unsupported_fields) > 0
    ):
        score -= 0.15
        classification_conf -= 0.15
        notes.append("unverified or rejected evidence present")

    if isinstance(telemetry, dict) and telemetry.get("repair_attempted") is True:
        score -= 0.08
        classification_conf -= 0.08
        notes.append("extraction required schema repair")

    if not is_explicit_cold:
        if signals.requirement_clarity.points < 12:
            score -= 0.25
            classification_conf -= 0.25
            notes.append("ambiguous requirement")
        if purchase_intent == "unknown":
            score -= 0.15
            classification_conf -= 0.15
            notes.append("unknown purchase intent")
    else:
        notes.append("explicit low-intent/out-of-scope cold classification supported")

    threshold_margin: int | None = None
    if numerical_score is not None and category is not None:
        if category == LeadCategory.HOT:
            threshold_margin = numerical_score - 75
        elif category == LeadCategory.WARM:
            threshold_margin = min(numerical_score - 40, 74 - numerical_score)
        else:
            threshold_margin = 39 - numerical_score
        if threshold_margin <= 2 and not is_explicit_cold:
            classification_conf -= 0.05
            notes.append(f"near category boundary (margin={threshold_margin})")

    bounded = round(max(0.0, min(1.0, score)), 3)
    bounded_classification = round(max(0.0, min(1.0, classification_conf)), 3)
    factors: dict[str, Any] = {
        "heuristic_version": "scoring_confidence_v2",
        "is_calibrated_probability": False,
        "extraction_confidence": base,
        "classification_confidence": bounded_classification,
        "scoring_confidence": bounded,
        "threshold_margin": threshold_margin,
        "is_explicit_cold": is_explicit_cold,
        "verified_evidence_count": verified_count,
        "rejected_evidence_count": len(rejected_items) if isinstance(rejected_items, list) else 0,
        "critical_missing_count": len(critical_missing),
        "conflict_count": len(conflicts) if isinstance(conflicts, dict) else 0,
        "repair_attempted": bool(
            isinstance(telemetry, dict) and telemetry.get("repair_attempted")
        ),
        "requirement_clarity_points": signals.requirement_clarity.points,
    }
    explanation = (
        "Deterministic scoring confidence (heuristic, not calibrated probability): "
        + ", ".join(notes)
        + "."
    )
    return ScoringConfidenceResult(
        score=bounded,
        classification_confidence=bounded_classification,
        explanation=explanation,
        factors=factors,
    )


class LeadScoringEngine:
    """Calculates deterministic 0-100 lead scores from Qualification snapshots."""

    def __init__(self, rubric: ScoringRubric | None = None) -> None:
        self._rubric = rubric or get_scoring_rubric()

    def _score_budget(
        self, qualification: Qualification, service_category: str | None
    ) -> SignalScore:
        max_pts = self._rubric.weights.budget_readiness
        fields = qualification.extracted_fields or {}
        budget_info = fields.get("budget", {})
        budget_status = (
            budget_info.get("budget_status")
            if isinstance(budget_info, dict)
            else None
        )
        budget_val = qualification.budget_amount

        if budget_status == "conflicting":
            return SignalScore(
                points=10,
                maximum=max_pts,
                reason="Conflicting budget observations across sources; scored conservatively.",
            )

        if budget_val is None or (budget_status is not None and budget_status != "known"):
            return SignalScore(
                points=10,
                maximum=max_pts,
                reason="Budget is unknown; conservative default applied.",
            )

        budget_decimal = Decimal(str(budget_val))
        target_range = self._rubric.resolve_budget_range(service_category)
        if target_range is None:
            return SignalScore(
                points=20,
                maximum=max_pts,
                reason="Budget provided; commercial fit not configured.",
            )

        if budget_decimal < target_range.min_amount:
            return SignalScore(
                points=0,
                maximum=max_pts,
                reason="Explicit budget is below the configured minimum budget threshold.",
            )
        if target_range.max_amount is None or budget_decimal <= target_range.max_amount:
            return SignalScore(
                points=max_pts,
                maximum=max_pts,
                reason="Explicit budget is within the configured target service range.",
            )
        return SignalScore(
            points=20,
            maximum=max_pts,
            reason="Budget exceeds configured target range; commercial fit requires confirmation.",
        )

    def _score_timeline(self, qualification: Qualification) -> SignalScore:
        max_pts = self._rubric.weights.timeline_urgency
        fields = qualification.extracted_fields or {}
        tl_info = fields.get("timeline", {})
        tl_status = tl_info.get("timeline_status") if isinstance(tl_info, dict) else None
        norm_tl = (
            tl_info.get("normalized_timeline")
            if isinstance(tl_info, dict)
            else None
        )

        if tl_status == "conflicting":
            return SignalScore(
                points=12,
                maximum=max_pts,
                reason="Conflicting timeline observations; scored conservatively.",
            )

        if tl_status != "known" or not norm_tl or norm_tl == "unknown":
            return SignalScore(
                points=12,
                maximum=max_pts,
                reason="Project timeline is unknown; conservative default applied.",
            )

        if norm_tl in ("immediate", "within_30_days"):
            return SignalScore(
                points=25,
                maximum=max_pts,
                reason="Immediate or within-30-day timeline stated.",
            )
        if norm_tl == "one_to_three_months":
            return SignalScore(
                points=20,
                maximum=max_pts,
                reason="Timeline expected within 1 to 3 months.",
            )
        if norm_tl == "three_to_six_months":
            return SignalScore(
                points=12,
                maximum=max_pts,
                reason="Timeline expected within 3 to 6 months.",
            )
        return SignalScore(
            points=8,
            maximum=max_pts,
            reason="Longer-term (>6 months) or flexible timeline.",
        )

    def _score_requirement_clarity(self, qualification: Qualification) -> SignalScore:
        max_pts = self._rubric.weights.requirement_clarity
        fields = qualification.extracted_fields or {}
        req_info = fields.get("business_requirement", {})

        if fields.get("out_of_scope") is True:
            return SignalScore(
                points=0,
                maximum=max_pts,
                reason="Confirmed out-of-scope or irrelevant request.",
            )

        business_need = qualification.need or (
            req_info.get("business_need") if isinstance(req_info, dict) else None
        )
        service_category = (
            req_info.get("service_category") if isinstance(req_info, dict) else None
        )
        summary = (
            req_info.get("requirement_summary") if isinstance(req_info, dict) else None
        )

        if business_need and (service_category or summary):
            return SignalScore(
                points=20,
                maximum=max_pts,
                reason="Clearly defined business need and service requirement.",
            )
        if business_need or service_category or summary:
            return SignalScore(
                points=12,
                maximum=max_pts,
                reason="Partially defined business requirement.",
            )
        return SignalScore(
            points=5,
            maximum=max_pts,
            reason="Very vague or unspecified requirement.",
        )

    def _score_decision_authority(self, qualification: Qualification) -> SignalScore:
        max_pts = self._rubric.weights.decision_authority
        fields = qualification.extracted_fields or {}
        dm_raw = fields.get("decision_maker")

        if qualification.decision_maker is True or dm_raw == "yes":
            return SignalScore(
                points=15,
                maximum=max_pts,
                reason="Confirmed decision-maker authority.",
            )
        if dm_raw == "influencer":
            return SignalScore(
                points=8,
                maximum=max_pts,
                reason="Influences purchasing decision.",
            )
        if qualification.decision_maker is False or dm_raw == "no":
            return SignalScore(
                points=2,
                maximum=max_pts,
                reason="Explicitly not involved in purchasing decision.",
            )
        return SignalScore(
            points=5,
            maximum=max_pts,
            reason="Decision-making authority is unknown.",
        )

    def _score_purchase_intent(self, qualification: Qualification) -> SignalScore:
        max_pts = self._rubric.weights.purchase_intent
        intent = (qualification.purchase_intent or "unknown").strip().lower()

        if intent == "high":
            return SignalScore(
                points=10,
                maximum=max_pts,
                reason="High commercial purchase intent observed.",
            )
        if intent == "medium":
            return SignalScore(
                points=7,
                maximum=max_pts,
                reason="Medium purchase intent observed.",
            )
        if intent == "low":
            return SignalScore(
                points=2,
                maximum=max_pts,
                reason="Low purchase intent observed.",
            )
        return SignalScore(
            points=5,
            maximum=max_pts,
            reason="Purchase intent is unknown.",
        )

    def score(
        self, lead: Lead, qualification: Qualification
    ) -> ScoreComputationResult:
        """Compute deterministic score, signals, category, and confidence."""
        _ = lead  # Lead passed for explicit signature & future channel context.
        fields = qualification.extracted_fields or {}
        req_info = fields.get("business_requirement", {})
        service_category = (
            req_info.get("service_category") if isinstance(req_info, dict) else None
        )

        signals = ScoringSignals(
            budget_readiness=self._score_budget(qualification, service_category),
            timeline_urgency=self._score_timeline(qualification),
            requirement_clarity=self._score_requirement_clarity(qualification),
            decision_authority=self._score_decision_authority(qualification),
            purchase_intent=self._score_purchase_intent(qualification),
        )

        total_score = (
            signals.budget_readiness.points
            + signals.timeline_urgency.points
            + signals.requirement_clarity.points
            + signals.decision_authority.points
            + signals.purchase_intent.points
        )
        if not (0 <= total_score <= 100):
            raise ValueError(f"Computed lead score {total_score} outside valid [0, 100] range.")

        category = self._rubric.classify(total_score)
        confidence_result = assess_scoring_confidence(
            qualification,
            signals=signals,
            numerical_score=total_score,
            category=category,
        )
        reason = build_score_explanation(
            category=category,
            numerical_score=total_score,
            signals=signals,
        )

        return ScoreComputationResult(
            numerical_score=total_score,
            category=category,
            reason=reason,
            confidence=confidence_result.score,
            confidence_explanation=confidence_result.explanation,
            confidence_factors=confidence_result.factors,
            signals=signals,
            rubric_version=self._rubric.version,
        )
