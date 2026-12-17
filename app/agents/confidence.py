"""Deterministic heuristic confidence calculation for AI qualification outputs."""

from dataclasses import dataclass
from typing import Any

from app.agents.extraction_parser import VerificationResult
from app.schemas.qualification import (
    DecisionMakerStatus,
    PurchaseIntent,
    StatusAvailability,
)


@dataclass(frozen=True)
class ConfidenceAssessment:
    """Heuristic confidence score (0..1) and contributing audit factors."""

    score: float
    explanation: str
    factors: dict[str, Any]
    is_calibrated_probability: bool = False


def assess_extraction_confidence(
    verification: VerificationResult,
    *,
    repair_attempted: bool = False,
) -> ConfidenceAssessment:
    """Compute a deterministic heuristic extraction confidence score between 0.0 and 1.0.

    Measures extraction quality and evidence grounding separately from commercial lead
    quality (score) and category boundary certainty (classification confidence).
    Not a statistically calibrated probability.
    """
    ext = verification.extraction
    score = 0.25
    notes: list[str] = ["schema validated"]

    has_need = bool(ext.business_need or ext.requirement_summary)
    if has_need:
        score += 0.25
        notes.append("business requirement extracted")
    elif ext.purchase_intent == PurchaseIntent.LOW:
        score += 0.10
        notes.append("explicit non-buying/out-of-scope signal extracted")
    else:
        notes.append("missing business requirement")

    if ext.budget_status == StatusAvailability.KNOWN:
        score += 0.10
        notes.append("budget known")
    elif ext.budget_status == StatusAvailability.CONFLICTING:
        score -= 0.15
        notes.append("conflicting budget observations")

    if ext.timeline_status == StatusAvailability.KNOWN:
        score += 0.10
        notes.append("timeline known")
    elif ext.timeline_status == StatusAvailability.CONFLICTING:
        score -= 0.15
        notes.append("conflicting timeline observations")

    if ext.purchase_intent != PurchaseIntent.UNKNOWN:
        score += 0.15
        notes.append(f"purchase intent={ext.purchase_intent.value}")

    if ext.decision_maker != DecisionMakerStatus.UNKNOWN:
        score += 0.05
    else:
        notes.append("decision-maker authority unknown")

    extractable_claims = sum(
        [
            1 if has_need else 0,
            1 if ext.budget_status == StatusAvailability.KNOWN else 0,
            1 if ext.timeline_status == StatusAvailability.KNOWN else 0,
            1 if (not has_need and ext.purchase_intent == PurchaseIntent.LOW) else 0,
        ]
    )
    verified_count = len(verification.verified_evidence)
    evidence_ratio = (
        min(verified_count / extractable_claims, 1.0)
        if extractable_claims > 0
        else 0.0
    )
    score += 0.25 * evidence_ratio

    if repair_attempted:
        score -= 0.15
        notes.append("schema repair required")

    rejected_count = len(verification.rejected_evidence)
    if rejected_count > 0:
        score -= 0.15 * rejected_count
        notes.append(f"{rejected_count} unverified evidence claim(s) rejected")

    if ext.risk_signals.prompt_injection_attempt:
        score -= 0.10
        notes.append("prompt injection attempt flagged")

    bounded_score = round(max(0.0, min(1.0, score)), 3)

    factors: dict[str, Any] = {
        "heuristic_version": "v1",
        "is_calibrated_probability": False,
        "has_business_requirement": has_need,
        "budget_status": ext.budget_status.value,
        "timeline_status": ext.timeline_status.value,
        "decision_maker": ext.decision_maker.value,
        "purchase_intent": ext.purchase_intent.value,
        "verified_evidence_count": verified_count,
        "rejected_evidence_count": rejected_count,
        "evidence_coverage_ratio": round(evidence_ratio, 3),
        "repair_attempted": repair_attempted,
        "conflict_count": len(verification.conflicts),
        "missing_fields_count": len(ext.missing_fields),
    }

    explanation = (
        "Heuristic confidence (not a calibrated probability): "
        + ", ".join(notes)
        + "."
    )

    return ConfidenceAssessment(
        score=bounded_score,
        explanation=explanation,
        factors=factors,
    )
