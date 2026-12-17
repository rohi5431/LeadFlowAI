"""Clarification question filtering and bounded generation (max 2 questions)."""

from app.agents.context_builder import QualificationContext
from app.schemas.qualification import (
    DecisionMakerStatus,
    QualificationExtraction,
    StatusAvailability,
)

_BUDGET_KEYWORDS = ("budget", "cost", "price", "pricing", "spend", "investment")
_TIMELINE_KEYWORDS = ("timeline", "when", "start", "deadline", "launch", "timeframe")
_NEED_KEYWORDS = ("need", "requirement", "looking for", "problem", "use case", "goal")
_DM_KEYWORDS = ("decision", "authority", "approve", "stakeholder", "who will")


def _is_question_already_answered(
    question: str, extraction: QualificationExtraction
) -> bool:
    lowered = question.lower()
    if extraction.budget_status == StatusAvailability.KNOWN and any(
        kw in lowered for kw in _BUDGET_KEYWORDS
    ):
        return True
    if extraction.timeline_status == StatusAvailability.KNOWN and any(
        kw in lowered for kw in _TIMELINE_KEYWORDS
    ):
        return True
    if extraction.business_need is not None and any(
        kw in lowered for kw in _NEED_KEYWORDS
    ):
        return True
    if extraction.decision_maker != DecisionMakerStatus.UNKNOWN and any(
        kw in lowered for kw in _DM_KEYWORDS
    ):
        return True
    return False


def finalize_clarification_questions(
    extraction: QualificationExtraction,
    context: QualificationContext,
) -> list[str]:
    """Filter redundant questions and generate up to 2 targeted clarification questions."""
    if extraction.risk_signals.opt_out_requested or extraction.risk_signals.legal_threat:
        # Suppress follow-up questions when customer requested opt-out or legal threats.
        return []

    filtered: list[str] = []
    for raw_q in extraction.clarification_questions:
        cleaned = raw_q.strip()
        if not cleaned:
            continue
        if _is_question_already_answered(cleaned, extraction):
            continue
        if cleaned not in filtered:
            filtered.append(cleaned)

    salutation = f"Hi {context.lead_name}, " if context.lead_name else ""

    if len(filtered) < 2 and extraction.business_need is None:
        q = (
            f"{salutation}could you share a bit more about the solution or workflow "
            "you are looking to build?"
        )
        if q not in filtered:
            filtered.append(q)

    if len(filtered) < 2 and extraction.budget_status != StatusAvailability.KNOWN:
        if extraction.budget_status == StatusAvailability.CONFLICTING:
            q = f"{salutation}could you confirm your intended project budget range?"
        else:
            q = "What is your approximate project budget?"
        if not any(any(kw in existing.lower() for kw in _BUDGET_KEYWORDS) for existing in filtered):
            filtered.append(q)

    if len(filtered) < 2 and extraction.timeline_status != StatusAvailability.KNOWN:
        if extraction.timeline_status == StatusAvailability.CONFLICTING:
            q = "Could you confirm your target start timeline for this project?"
        else:
            q = "When would you like to start the project?"
        has_timeline_q = any(
            any(kw in existing.lower() for kw in _TIMELINE_KEYWORDS)
            for existing in filtered
        )
        if not has_timeline_q:
            filtered.append(q)

    if len(filtered) < 2 and extraction.decision_maker == DecisionMakerStatus.UNKNOWN:
        q = (
            "Are you the primary decision-maker for this project, "
            "or will other stakeholders be involved?"
        )
        if not any(any(kw in existing.lower() for kw in _DM_KEYWORDS) for existing in filtered):
            filtered.append(q)

    return filtered[:2]
