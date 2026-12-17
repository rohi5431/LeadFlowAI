"""Deterministic routing engine combining score, confidence, guardrails, and policy."""

from app.database.models import Lead, LeadScore, Qualification
from app.schemas.routing import HandoffReason, RouteDecisionType, RoutingDecision
from app.services.status_manager import LeadStatus


def _pick_warm_clarification_question(qualification: Qualification) -> str:
    """Select one relevant missing-information question without repeating known fields."""
    fields = qualification.extracted_fields or {}
    questions = fields.get("clarification_questions", [])
    budget_status = (fields.get("budget") or {}).get("budget_status")
    timeline_status = (fields.get("timeline") or {}).get("timeline_status")

    if isinstance(questions, list):
        for raw_q in questions:
            if not isinstance(raw_q, str) or not raw_q.strip():
                continue
            q = raw_q.strip()
            lowered = q.lower()
            if budget_status == "known" and any(
                k in lowered for k in ("budget", "cost", "price", "spend")
            ):
                continue
            if timeline_status == "known" and any(
                k in lowered for k in ("timeline", "when", "start", "deadline")
            ):
                continue
            return q

    if budget_status != "known":
        return "your approximate project budget?"
    if timeline_status != "known":
        return "your target timeline to get started?"
    if not qualification.need:
        return "a brief overview of the specific use case you want to automate?"
    return "whether you are the primary decision-maker for this initiative?"


class RoutingEngine:
    """Deterministically selects next business action respecting safety precedence."""

    @staticmethod
    def decide(
        *,
        lead: Lead,
        score: LeadScore,
        qualification: Qualification,
        automated_message_count: int,
        confidence_threshold: float = 0.70,
        max_automated_messages: int = 3,
        booking_url: str | None = None,
        include_cold_nurture: bool = False,
    ) -> RoutingDecision:
        """Apply strict precedence rules to determine the routing decision."""
        fields = qualification.extracted_fields or {}
        risk_flags = fields.get("risk_flags") or {}
        conflicts = fields.get("conflicts") or {}

        # Precedence 1: Explicit opt-out suppresses all automated communication.
        if (
            risk_flags.get("opt_out_requested") is True
            or lead.status == LeadStatus.OPTED_OUT.value
        ):
            return RoutingDecision(
                route=RouteDecisionType.OPT_OUT_SUPPRESSED,
                action_type="suppress_communication",
                reason="Customer opted out; automated communication is suppressed.",
                requires_human=False,
                suppress_communication=True,
                suppression_reason="opt_out_requested",
            )

        # Precedence 2: Sensitive-case overrides require immediate human handover.
        sensitive_priority: list[tuple[str, HandoffReason, str]] = [
            (
                "legal_threat",
                HandoffReason.LEGAL_THREAT,
                "Legal threat detected; immediate human handover required.",
            ),
            (
                "abusive_content",
                HandoffReason.ABUSIVE_CONTENT,
                "Abusive content detected; immediate human handover required.",
            ),
            (
                "complaint",
                HandoffReason.COMPLAINT,
                "Customer complaint detected; immediate human handover required.",
            ),
            (
                "human_requested",
                HandoffReason.HUMAN_REQUESTED,
                "Customer explicitly requested human assistance.",
            ),
        ]
        for flag_key, reason_enum, reason_text in sensitive_priority:
            if risk_flags.get(flag_key) is True:
                return RoutingDecision(
                    route=RouteDecisionType.HUMAN_HANDOVER,
                    action_type="create_handoff",
                    reason=reason_text,
                    requires_human=True,
                    handoff_reason=reason_enum,
                )

        # Precedence 3: Conflicting sources or low scoring confidence -> human review.
        if isinstance(conflicts, dict) and len(conflicts) > 0:
            return RoutingDecision(
                route=RouteDecisionType.HUMAN_REVIEW,
                action_type="create_handoff",
                reason="Conflicting qualification observations require human review.",
                requires_human=True,
                handoff_reason=HandoffReason.CONFLICTING_IDENTITY_OR_EVIDENCE,
            )

        score_confidence = score.confidence if score.confidence is not None else 0.0
        if score_confidence < confidence_threshold:
            return RoutingDecision(
                route=RouteDecisionType.HUMAN_REVIEW,
                action_type="create_handoff",
                reason=(
                    f"Scoring confidence ({score_confidence:.2f}) is below threshold "
                    f"({confidence_threshold:.2f}); routed for human review."
                ),
                requires_human=True,
                handoff_reason=HandoffReason.LOW_CONFIDENCE,
            )

        # Precedence 4: Deterministic Hot / Warm / Cold classification + rate limits.
        category = score.category.strip().lower()

        if category == "hot":
            if automated_message_count >= max_automated_messages:
                return RoutingDecision(
                    route=RouteDecisionType.HUMAN_REVIEW,
                    action_type="suppress_and_handoff",
                    reason=(
                        "Lead qualifies as HOT, but maximum automated messages per lead "
                        "has been reached; routed to human review."
                    ),
                    requires_human=True,
                    handoff_reason=HandoffReason.MESSAGE_LIMIT_EXCEEDED,
                    suppress_communication=True,
                    suppression_reason="message_limit_exceeded",
                )
            return RoutingDecision(
                route=RouteDecisionType.HOT_CONSULTATION,
                action_type="consultation_invitation",
                reason="HOT lead cleared confidence and safety checks for consultation invite.",
                booking_url=booking_url,
            )

        if category == "warm":
            if automated_message_count >= max_automated_messages:
                return RoutingDecision(
                    route=RouteDecisionType.HUMAN_REVIEW,
                    action_type="suppress_and_handoff",
                    reason=(
                        "Lead qualifies as WARM, but maximum automated messages per lead "
                        "has been reached; routed to human review."
                    ),
                    requires_human=True,
                    handoff_reason=HandoffReason.MESSAGE_LIMIT_EXCEEDED,
                    suppress_communication=True,
                    suppression_reason="message_limit_exceeded",
                )
            question = _pick_warm_clarification_question(qualification)
            return RoutingDecision(
                route=RouteDecisionType.WARM_FOLLOWUP,
                action_type="personalized_followup",
                reason="WARM lead routed for personalized follow-up to gather missing info.",
                clarification_question=question,
            )

        # COLD default: park without sending aggressive sales follow-up.
        if include_cold_nurture:
            if automated_message_count >= max_automated_messages:
                return RoutingDecision(
                    route=RouteDecisionType.COLD_PARK,
                    action_type="park_lead",
                    reason="COLD lead parked; automated message limit reached.",
                    suppress_communication=True,
                    suppression_reason="message_limit_exceeded",
                )
            return RoutingDecision(
                route=RouteDecisionType.COLD_PARK,
                action_type="cold_nurture",
                reason="COLD lead routed to low-touch nurture message.",
            )

        return RoutingDecision(
            route=RouteDecisionType.COLD_PARK,
            action_type="park_lead",
            reason="COLD lead parked without outbound sales communication.",
        )
