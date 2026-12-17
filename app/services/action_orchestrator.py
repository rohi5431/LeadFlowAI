"""Action orchestrator, idempotent simulated execution, and full lead pipeline."""

import time

from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.actions.message_generator import generate_followup_message
from app.actions.simulated_delivery import (
    SimulatedDeliveryService,
    to_outbound_message_response,
)
from app.core.exceptions import ResourceNotFoundError, UnprocessableEntityError
from app.core.logging import get_logger
from app.database.models import (
    Activity,
    HumanHandoff,
    Lead,
    LeadScore,
    OutboundMessage,
    Qualification,
)
from app.schemas.actions import (
    ActionExecutionResult,
    OutboundMessageListResponse,
    ProcessLeadResponse,
    RouteExecutionResponse,
)
from app.schemas.routing import (
    HandoffReason,
    HumanHandoffResponse,
    RouteDecisionType,
    RoutingDecision,
)
from app.scoring.rubric import BudgetTargetRange
from app.services.handoff_service import HandoffService
from app.services.lead_scoring import resolve_target_qualification, score_lead
from app.services.routing import RoutingEngine
from app.services.status_manager import LeadStatus, StatusManager

logger = get_logger(__name__)


def build_action_key(
    *,
    lead_id: int,
    qualification_id: int,
    rubric_version: str,
    action_type: str,
) -> str:
    """Build deterministic idempotency key for an outbound communication action."""
    return (
        f"lead:{lead_id}:qual:{qualification_id}:"
        f"rubric:{rubric_version}:action:{action_type}"
    )


def count_automated_messages(db: Session, lead_id: int) -> int:
    """Count automated outbound messages sent/simulated for a lead."""
    stmt = select(func.count(OutboundMessage.id)).where(
        OutboundMessage.lead_id == lead_id,
        OutboundMessage.message_type != "human_authored",
    )
    return int(db.execute(stmt).scalar_one())


def _preferred_channel(lead: Lead) -> str:
    if lead.normalized_email:
        return "email"
    if lead.primary_source == "instagram":
        return "instagram_dm"
    if lead.normalized_phone:
        return "sms"
    return lead.primary_source


def _to_handoff_response(row: HumanHandoff) -> HumanHandoffResponse:
    return HumanHandoffResponse(
        id=row.id,
        lead_id=row.lead_id,
        reason=row.reason,
        status=row.status,
        assigned_to=row.assigned_to,
        resolved_by=row.resolved_by,
        resolution_note=row.resolution_note,
        context_snapshot=dict(row.context_snapshot or {}),
        created_at=row.created_at,
        resolved_at=row.resolved_at,
    )


def _has_activity_for_suppression(
    db: Session, lead_id: int, qualification_id: int, suppression_reason: str
) -> bool:
    rows = (
        db.execute(
            select(Activity).where(
                Activity.lead_id == lead_id,
                Activity.event_type == "action.suppressed",
            )
        )
        .scalars()
        .all()
    )
    for row in rows:
        meta = row.event_metadata or {}
        if (
            meta.get("qualification_id") == qualification_id
            and meta.get("suppression_reason") == suppression_reason
        ):
            return True
    return False


class ActionOrchestrator:
    """Executes validated routing decisions with idempotency, rate limits, and opt-out guards."""

    @staticmethod
    def execute(
        db: Session,
        *,
        lead: Lead,
        score: LeadScore,
        qualification: Qualification,
        decision: RoutingDecision,
        template_version: str = "v1",
        max_automated_messages: int = 3,
        simulation_mode: bool = True,
    ) -> ActionExecutionResult:
        """Execute a RoutingDecision transactionally and return the ActionExecutionResult."""
        rubric_version = score.rubric_version or "lead_scoring_v1"

        # 1. Opt-out suppression path
        if decision.route == RouteDecisionType.OPT_OUT_SUPPRESSED:
            already_suppressed = _has_activity_for_suppression(
                db, lead.id, qualification.id, "opt_out_requested"
            )
            if not already_suppressed:
                db.add(
                    Activity(
                        lead_id=lead.id,
                        event_type="routing.selected",
                        description=decision.reason,
                        event_metadata={
                            "route": decision.route.value,
                            "action_type": decision.action_type,
                            "score_id": score.id,
                            "qualification_id": qualification.id,
                        },
                    )
                )
                db.add(
                    Activity(
                        lead_id=lead.id,
                        event_type="action.suppressed",
                        description="Automated communication suppressed due to customer opt-out.",
                        event_metadata={
                            "qualification_id": qualification.id,
                            "suppression_reason": "opt_out_requested",
                            "route": decision.route.value,
                        },
                    )
                )
            if lead.status != LeadStatus.OPTED_OUT.value:
                StatusManager.transition(
                    db,
                    lead,
                    LeadStatus.OPTED_OUT,
                    reason="opt_out_detected",
                )
            db.commit()
            logger.info(
                "Communication suppressed due to opt-out (lead_id=%s, score_id=%s, route=%s)",
                lead.id,
                score.id,
                decision.route.value,
            )
            return ActionExecutionResult(
                action_type=decision.action_type,
                executed=not already_suppressed,
                is_simulated=simulation_mode,
                external_delivery_executed=False,
                is_duplicate_action=already_suppressed,
                suppressed=True,
                suppression_reason=decision.suppression_reason,
                lead_status=lead.status,
            )

        # 2. Human handover / human review path
        if decision.requires_human and decision.handoff_reason is not None:
            context_snapshot = {
                "qualification_id": qualification.id,
                "score_id": score.id,
                "numerical_score": score.numerical_score,
                "category": score.category,
                "confidence": score.confidence,
                "rubric_version": rubric_version,
                "route": decision.route.value,
                "routing_reason": decision.reason,
            }
            handoff, created = HandoffService.create_or_get_active_handoff(
                db,
                lead_id=lead.id,
                reason=decision.handoff_reason,
                context_snapshot=context_snapshot,
            )
            if created:
                db.add(
                    Activity(
                        lead_id=lead.id,
                        event_type="routing.selected",
                        description=decision.reason,
                        event_metadata={
                            "route": decision.route.value,
                            "action_type": decision.action_type,
                            "score_id": score.id,
                            "qualification_id": qualification.id,
                            "handoff_reason": decision.handoff_reason.value,
                        },
                    )
                )
                if decision.suppress_communication and decision.suppression_reason:
                    db.add(
                        Activity(
                            lead_id=lead.id,
                            event_type="action.suppressed",
                            description=(
                                "Automated communication suppressed "
                                f"({decision.suppression_reason})."
                            ),
                            event_metadata={
                                "qualification_id": qualification.id,
                                "suppression_reason": decision.suppression_reason,
                                "route": decision.route.value,
                            },
                        )
                    )
                if lead.status not in (
                    LeadStatus.HANDED_OVER.value,
                    LeadStatus.OPTED_OUT.value,
                    LeadStatus.CLOSED.value,
                ):
                    StatusManager.transition(
                        db,
                        lead,
                        LeadStatus.HANDED_OVER,
                        reason=f"handoff:{decision.handoff_reason.value}",
                    )
            db.commit()
            db.refresh(handoff)
            logger.info(
                "Human handover processed (lead_id=%s, handoff_id=%s, reason=%s, created=%s)",
                lead.id,
                handoff.id,
                decision.handoff_reason.value,
                created,
            )
            return ActionExecutionResult(
                action_type=decision.action_type,
                executed=created,
                is_simulated=simulation_mode,
                external_delivery_executed=False,
                is_duplicate_action=not created,
                suppressed=decision.suppress_communication,
                suppression_reason=decision.suppression_reason,
                lead_status=lead.status,
                handoff=_to_handoff_response(handoff),
            )

        # 3. Cold park (no outbound message)
        if decision.action_type == "park_lead":
            already_parked = lead.status == LeadStatus.PARKED.value
            if not already_parked:
                db.add(
                    Activity(
                        lead_id=lead.id,
                        event_type="routing.selected",
                        description=decision.reason,
                        event_metadata={
                            "route": decision.route.value,
                            "action_type": decision.action_type,
                            "score_id": score.id,
                            "qualification_id": qualification.id,
                        },
                    )
                )
                if decision.suppress_communication and decision.suppression_reason:
                    db.add(
                        Activity(
                            lead_id=lead.id,
                            event_type="action.suppressed",
                            description=(
                                "Automated communication suppressed "
                                f"({decision.suppression_reason})."
                            ),
                            event_metadata={
                                "qualification_id": qualification.id,
                                "suppression_reason": decision.suppression_reason,
                            },
                        )
                    )
                if lead.status not in (
                    LeadStatus.OPTED_OUT.value,
                    LeadStatus.CLOSED.value,
                ):
                    StatusManager.transition(
                        db, lead, LeadStatus.PARKED, reason="cold_lead_parked"
                    )
                db.commit()
            return ActionExecutionResult(
                action_type="park_lead",
                executed=not already_parked,
                is_simulated=simulation_mode,
                external_delivery_executed=False,
                is_duplicate_action=already_parked,
                suppressed=decision.suppress_communication,
                suppression_reason=decision.suppression_reason,
                lead_status=lead.status,
            )

        # 4. Outbound template-based simulated message (HOT, WARM, or COLD nurture)
        action_key = build_action_key(
            lead_id=lead.id,
            qualification_id=qualification.id,
            rubric_version=rubric_version,
            action_type=decision.action_type,
        )
        existing_msg = db.execute(
            select(OutboundMessage).where(OutboundMessage.action_key == action_key)
        ).scalar_one_or_none()
        if existing_msg is not None:
            logger.info(
                "Duplicate action_key detected; returning existing OutboundMessage "
                "(lead_id=%s, action_key=%s)",
                lead.id,
                action_key,
            )
            return ActionExecutionResult(
                action_type=decision.action_type,
                executed=False,
                is_simulated=True,
                external_delivery_executed=False,
                is_duplicate_action=True,
                suppressed=False,
                lead_status=lead.status,
                outbound_message=to_outbound_message_response(existing_msg),
            )

        # Re-check opt-out and message rate limit immediately before persisting outbound action.
        db.refresh(lead)
        risk_flags = (qualification.extracted_fields or {}).get("risk_flags") or {}
        if (
            lead.status == LeadStatus.OPTED_OUT.value
            or risk_flags.get("opt_out_requested") is True
        ):
            db.add(
                Activity(
                    lead_id=lead.id,
                    event_type="action.suppressed",
                    description="Outbound action blocked by pre-commit opt-out recheck.",
                    event_metadata={
                        "qualification_id": qualification.id,
                        "suppression_reason": "opt_out_race_protection",
                        "action_key": action_key,
                    },
                )
            )
            if lead.status != LeadStatus.OPTED_OUT.value:
                StatusManager.transition(
                    db, lead, LeadStatus.OPTED_OUT, reason="opt_out_precommit_recheck"
                )
            db.commit()
            return ActionExecutionResult(
                action_type="suppress_communication",
                executed=False,
                is_simulated=simulation_mode,
                external_delivery_executed=False,
                suppressed=True,
                suppression_reason="opt_out_requested",
                lead_status=lead.status,
            )

        current_auto_count = count_automated_messages(db, lead.id)
        if current_auto_count >= max_automated_messages:
            handoff, _ = HandoffService.create_or_get_active_handoff(
                db,
                lead_id=lead.id,
                reason=HandoffReason.MESSAGE_LIMIT_EXCEEDED,
                context_snapshot={
                    "qualification_id": qualification.id,
                    "score_id": score.id,
                    "automated_message_count": current_auto_count,
                    "max_automated_messages": max_automated_messages,
                },
            )
            db.add(
                Activity(
                    lead_id=lead.id,
                    event_type="action.suppressed",
                    description="Automated message suppressed; per-lead message limit reached.",
                    event_metadata={
                        "qualification_id": qualification.id,
                        "suppression_reason": "message_limit_exceeded",
                        "automated_message_count": current_auto_count,
                        "max_automated_messages": max_automated_messages,
                    },
                )
            )
            if lead.status not in (
                LeadStatus.HANDED_OVER.value,
                LeadStatus.OPTED_OUT.value,
                LeadStatus.CLOSED.value,
            ):
                StatusManager.transition(
                    db, lead, LeadStatus.HANDED_OVER, reason="message_limit_exceeded"
                )
            db.commit()
            db.refresh(handoff)
            return ActionExecutionResult(
                action_type="suppress_and_handoff",
                executed=False,
                is_simulated=simulation_mode,
                external_delivery_executed=False,
                suppressed=True,
                suppression_reason="message_limit_exceeded",
                lead_status=lead.status,
                handoff=_to_handoff_response(handoff),
            )

        template_name = (
            "hot"
            if decision.route == RouteDecisionType.HOT_CONSULTATION
            else ("warm" if decision.route == RouteDecisionType.WARM_FOLLOWUP else "cold")
        )
        message_body = generate_followup_message(
            template_name=template_name,
            lead_name=lead.name,
            business_need=qualification.need,
            booking_url=decision.booking_url,
            clarification_question=decision.clarification_question,
            template_version=template_version,
        )
        channel = _preferred_channel(lead)

        try:
            db.add(
                Activity(
                    lead_id=lead.id,
                    event_type="routing.selected",
                    description=decision.reason,
                    event_metadata={
                        "route": decision.route.value,
                        "action_type": decision.action_type,
                        "score_id": score.id,
                        "qualification_id": qualification.id,
                        "action_key": action_key,
                    },
                )
            )
            db.add(
                Activity(
                    lead_id=lead.id,
                    event_type="action.created",
                    description=f"Outbound {decision.action_type} action created.",
                    event_metadata={
                        "action_key": action_key,
                        "action_type": decision.action_type,
                        "channel": channel,
                        "template_version": template_version,
                    },
                )
            )
            outbound = SimulatedDeliveryService.record_simulated_message(
                db,
                lead_id=lead.id,
                action_key=action_key,
                channel=channel,
                message_type=decision.action_type,
                message_body=message_body,
            )
            if lead.status not in (
                LeadStatus.OPTED_OUT.value,
                LeadStatus.CLOSED.value,
                LeadStatus.FOLLOW_UP_SENT.value,
            ):
                StatusManager.transition(
                    db,
                    lead,
                    LeadStatus.FOLLOW_UP_SENT,
                    reason=f"action:{decision.action_type}",
                )
            db.commit()
            db.refresh(outbound)
        except IntegrityError:
            db.rollback()
            winner = db.execute(
                select(OutboundMessage).where(OutboundMessage.action_key == action_key)
            ).scalar_one_or_none()
            if winner is not None:
                return ActionExecutionResult(
                    action_type=decision.action_type,
                    executed=False,
                    is_simulated=True,
                    external_delivery_executed=False,
                    is_duplicate_action=True,
                    lead_status=lead.status,
                    outbound_message=to_outbound_message_response(winner),
                )
            raise
        except Exception:
            db.rollback()
            raise

        return ActionExecutionResult(
            action_type=decision.action_type,
            executed=True,
            is_simulated=True,
            external_delivery_executed=False,
            is_duplicate_action=False,
            suppressed=False,
            lead_status=lead.status,
            outbound_message=to_outbound_message_response(outbound),
        )


def _resolve_latest_score(
    db: Session, *, lead_id: int, score_id: int | None = None
) -> LeadScore:
    if score_id is not None:
        score = db.get(LeadScore, score_id)
        if score is None:
            raise ResourceNotFoundError(f"LeadScore {score_id} was not found.")
        if score.lead_id != lead_id:
            raise UnprocessableEntityError(
                f"LeadScore {score_id} does not belong to Lead {lead_id}."
            )
        return score

    score = (
        db.execute(
            select(LeadScore)
            .where(LeadScore.lead_id == lead_id)
            .order_by(LeadScore.created_at.desc(), LeadScore.id.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    if score is None:
        raise UnprocessableEntityError(
            f"Lead {lead_id} has no LeadScore record; run scoring first."
        )
    return score


def route_lead(
    db: Session,
    *,
    lead_id: int,
    score_id: int | None = None,
    confidence_threshold: float = 0.70,
    max_automated_messages: int = 3,
    booking_url: str | None = None,
    template_version: str = "v1",
    simulation_mode: bool = True,
    include_cold_nurture: bool = False,
) -> RouteExecutionResponse:
    """Route a lead using an existing LeadScore and Qualification snapshot."""
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise ResourceNotFoundError(f"Lead {lead_id} was not found.")

    score = _resolve_latest_score(db, lead_id=lead_id, score_id=score_id)
    qualification = resolve_target_qualification(
        db, lead_id=lead_id, qualification_id=score.qualification_id
    )
    auto_count = count_automated_messages(db, lead.id)

    decision = RoutingEngine.decide(
        lead=lead,
        score=score,
        qualification=qualification,
        automated_message_count=auto_count,
        confidence_threshold=confidence_threshold,
        max_automated_messages=max_automated_messages,
        booking_url=booking_url,
        include_cold_nurture=include_cold_nurture,
    )
    action_result = ActionOrchestrator.execute(
        db,
        lead=lead,
        score=score,
        qualification=qualification,
        decision=decision,
        template_version=template_version,
        max_automated_messages=max_automated_messages,
        simulation_mode=simulation_mode,
    )

    return RouteExecutionResponse(
        lead_id=lead.id,
        score_id=score.id,
        qualification_id=qualification.id,
        routing=decision,
        action=action_result,
    )


def process_lead_pipeline(
    db: Session,
    *,
    lead_id: int,
    qualification_id: int | None = None,
    rubric_version: str = "lead_scoring_v1",
    budget_ranges: dict[str, BudgetTargetRange] | None = None,
    confidence_threshold: float = 0.70,
    max_automated_messages: int = 3,
    booking_url: str | None = None,
    template_version: str = "v1",
    simulation_mode: bool = True,
    include_cold_nurture: bool = False,
) -> ProcessLeadResponse:
    """Execute the complete Phase 4 pipeline: score -> guardrails -> route -> action."""
    start = time.perf_counter()

    score_resp = score_lead(
        db,
        lead_id=lead_id,
        qualification_id=qualification_id,
        rubric_version=rubric_version,
        budget_ranges=budget_ranges,
    )
    route_resp = route_lead(
        db,
        lead_id=lead_id,
        score_id=score_resp.id,
        confidence_threshold=confidence_threshold,
        max_automated_messages=max_automated_messages,
        booking_url=booking_url,
        template_version=template_version,
        simulation_mode=simulation_mode,
        include_cold_nurture=include_cold_nurture,
    )

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    logger.info(
        "Phase 4 pipeline completed (lead_id=%s, qualification_id=%s, score_id=%s, "
        "category=%s, route=%s, action_type=%s, duplicate_action=%s, latency_ms=%s)",
        lead_id,
        route_resp.qualification_id,
        score_resp.id,
        score_resp.category.value,
        route_resp.routing.route.value,
        route_resp.action.action_type,
        route_resp.action.is_duplicate_action,
        latency_ms,
    )

    return ProcessLeadResponse(
        lead_id=lead_id,
        qualification_id=route_resp.qualification_id or score_resp.qualification_id or 0,
        score=score_resp,
        routing=route_resp.routing,
        action=route_resp.action,
        audit_summary={
            "latency_ms": latency_ms,
            "is_duplicate_score": score_resp.is_duplicate_score,
            "is_duplicate_action": route_resp.action.is_duplicate_action,
            "rubric_version": rubric_version,
            "simulation_mode": simulation_mode,
        },
    )


def get_lead_outbound_messages(
    db: Session, lead_id: int
) -> OutboundMessageListResponse:
    """Return chronological outbound messages and simulated delivery statuses for a lead."""
    lead_exists = db.execute(select(exists().where(Lead.id == lead_id))).scalar_one()
    if not lead_exists:
        raise ResourceNotFoundError(f"Lead {lead_id} was not found.")

    rows = (
        db.execute(
            select(OutboundMessage)
            .where(OutboundMessage.lead_id == lead_id)
            .order_by(OutboundMessage.created_at.asc(), OutboundMessage.id.asc())
        )
        .scalars()
        .all()
    )
    return OutboundMessageListResponse(
        lead_id=lead_id,
        items=[to_outbound_message_response(row) for row in rows],
    )
