"""Deterministic human-readable score explanation generator."""

from app.schemas.scoring import LeadCategory, ScoringSignals


def build_score_explanation(
    *,
    category: LeadCategory,
    numerical_score: int,
    signals: ScoringSignals,
) -> str:
    """Synthesize a concise evidence-backed explanation from individual signal outcomes."""
    parts = [
        f"Classified as {category.value.upper()} ({numerical_score}/100):",
        f"budget ({signals.budget_readiness.points}/{signals.budget_readiness.maximum})",
        f"timeline ({signals.timeline_urgency.points}/{signals.timeline_urgency.maximum})",
        f"requirement ({signals.requirement_clarity.points}/{signals.requirement_clarity.maximum})",
        f"authority ({signals.decision_authority.points}/{signals.decision_authority.maximum})",
        f"intent ({signals.purchase_intent.points}/{signals.purchase_intent.maximum}).",
    ]
    return " ".join(parts)
