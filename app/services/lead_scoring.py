"""Application service for deterministic lead scoring and score history queries."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ResourceNotFoundError, UnprocessableEntityError
from app.core.logging import get_logger
from app.database.models import Activity, Lead, LeadScore, Qualification
from app.schemas.scoring import (
    LeadCategory,
    LeadScoreDetailResponse,
    LeadScoreHistoryResponse,
    LeadScoreResponse,
    LeadScoreSummary,
)
from app.scoring.rubric import BudgetTargetRange, get_scoring_rubric
from app.scoring.scoring_engine import LeadScoringEngine
from app.services.status_manager import LeadStatus, StatusManager

logger = get_logger(__name__)


def resolve_target_qualification(
    db: Session,
    *,
    lead_id: int,
    qualification_id: int | None = None,
) -> Qualification:
    """Retrieve the specified Qualification or the latest successful snapshot for a lead."""
    if qualification_id is not None:
        qual = db.get(Qualification, qualification_id)
        if qual is None:
            raise ResourceNotFoundError(
                f"Qualification {qualification_id} was not found."
            )
        if qual.lead_id != lead_id:
            raise UnprocessableEntityError(
                f"Qualification {qualification_id} does not belong to Lead {lead_id}."
            )
        return qual

    stmt = (
        select(Qualification)
        .where(Qualification.lead_id == lead_id)
        .order_by(Qualification.created_at.desc(), Qualification.id.desc())
        .limit(1)
    )
    qual = db.execute(stmt).scalar_one_or_none()
    if qual is None:
        raise UnprocessableEntityError(
            f"Lead {lead_id} has no qualification snapshot to score."
        )
    return qual


def _to_score_response(
    row: LeadScore, *, is_duplicate_score: bool = False
) -> LeadScoreResponse:
    return LeadScoreResponse(
        id=row.id,
        lead_id=row.lead_id,
        qualification_id=row.qualification_id,
        numerical_score=row.numerical_score,
        category=LeadCategory(row.category),
        reason=row.reason,
        confidence=row.confidence,
        signals=dict(row.signals or {}),
        rubric_version=row.rubric_version,
        is_duplicate_score=is_duplicate_score,
        created_at=row.created_at,
    )


def score_lead(
    db: Session,
    *,
    lead_id: int,
    qualification_id: int | None = None,
    rubric_version: str = "lead_scoring_v1",
    budget_ranges: dict[str, BudgetTargetRange] | None = None,
) -> LeadScoreResponse:
    """Calculate and persist a deterministic LeadScore idempotently per snapshot + rubric."""
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise ResourceNotFoundError(f"Lead {lead_id} was not found.")

    qualification = resolve_target_qualification(
        db, lead_id=lead_id, qualification_id=qualification_id
    )

    existing_stmt = (
        select(LeadScore)
        .where(
            LeadScore.lead_id == lead.id,
            LeadScore.qualification_id == qualification.id,
            LeadScore.rubric_version == rubric_version,
        )
        .order_by(LeadScore.created_at.desc(), LeadScore.id.desc())
        .limit(1)
    )
    existing_score = db.execute(existing_stmt).scalar_one_or_none()
    if existing_score is not None:
        logger.info(
            "Returning existing LeadScore (score_id=%s, lead_id=%s, "
            "qualification_id=%s, rubric=%s)",
            existing_score.id,
            lead.id,
            qualification.id,
            rubric_version,
        )
        return _to_score_response(existing_score, is_duplicate_score=True)

    rubric = get_scoring_rubric(rubric_version, budget_ranges=budget_ranges)
    computed = LeadScoringEngine(rubric).score(lead, qualification)

    signals_payload = {
        "breakdown": computed.signals.model_dump(mode="json"),
        "confidence_explanation": computed.confidence_explanation,
        "confidence_factors": computed.confidence_factors,
    }

    try:
        lead_score = LeadScore(
            lead_id=lead.id,
            qualification_id=qualification.id,
            numerical_score=computed.numerical_score,
            category=computed.category.value,
            reason=computed.reason,
            confidence=computed.confidence,
            signals=signals_payload,
            rubric_version=computed.rubric_version,
        )
        db.add(lead_score)
        db.flush()

        risk_flags = (qualification.extracted_fields or {}).get("risk_flags") or {}
        prompt_injection_flagged = bool(risk_flags.get("prompt_injection_attempt"))

        db.add(
            Activity(
                lead_id=lead.id,
                event_type="scoring.completed",
                description=(
                    f"Lead scored {computed.numerical_score}/100 "
                    f"({computed.category.value.upper()})."
                ),
                event_metadata={
                    "score_id": lead_score.id,
                    "qualification_id": qualification.id,
                    "numerical_score": computed.numerical_score,
                    "category": computed.category.value,
                    "confidence": computed.confidence,
                    "rubric_version": computed.rubric_version,
                    "prompt_injection_flagged": prompt_injection_flagged,
                },
            )
        )

        # Advance active lifecycle status cleanly into 'scored' when permitted.
        if lead.status == LeadStatus.NEW.value:
            StatusManager.transition(
                db,
                lead,
                LeadStatus.QUALIFYING,
                reason="qualification_snapshot_evaluated",
            )
            StatusManager.transition(
                db,
                lead,
                LeadStatus.SCORED,
                reason=f"scored:{lead_score.id}",
            )
        elif lead.status in (
            LeadStatus.QUALIFYING.value,
            LeadStatus.AWAITING_INFORMATION.value,
            LeadStatus.FOLLOW_UP_SENT.value,
            LeadStatus.HANDED_OVER.value,
        ):
            StatusManager.transition(
                db,
                lead,
                LeadStatus.SCORED,
                reason=f"scored:{lead_score.id}",
            )

        db.commit()
        db.refresh(lead_score)
    except Exception:
        db.rollback()
        raise

    logger.info(
        "Lead scored (lead_id=%s, qualification_id=%s, score_id=%s, "
        "category=%s, score=%s, confidence=%s, rubric_version=%s)",
        lead.id,
        qualification.id,
        lead_score.id,
        lead_score.category,
        lead_score.numerical_score,
        lead_score.confidence,
        lead_score.rubric_version,
    )
    return _to_score_response(lead_score, is_duplicate_score=False)


def get_lead_scores(db: Session, lead_id: int) -> LeadScoreHistoryResponse:
    """Return chronological LeadScore history for a lead."""
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise ResourceNotFoundError(f"Lead {lead_id} was not found.")

    rows = (
        db.execute(
            select(LeadScore)
            .where(LeadScore.lead_id == lead_id)
            .order_by(LeadScore.created_at.asc(), LeadScore.id.asc())
        )
        .scalars()
        .all()
    )
    items = [
        LeadScoreSummary(
            id=row.id,
            lead_id=row.lead_id,
            qualification_id=row.qualification_id,
            numerical_score=row.numerical_score,
            category=row.category,
            reason=row.reason,
            confidence=row.confidence,
            rubric_version=row.rubric_version,
            created_at=row.created_at,
        )
        for row in rows
    ]
    return LeadScoreHistoryResponse(lead_id=lead_id, items=items)


def get_score_detail(db: Session, score_id: int) -> LeadScoreDetailResponse:
    """Return detailed scoring explanation and signals for a score snapshot."""
    row = db.get(LeadScore, score_id)
    if row is None:
        raise ResourceNotFoundError(f"LeadScore {score_id} was not found.")

    return LeadScoreDetailResponse(
        id=row.id,
        lead_id=row.lead_id,
        qualification_id=row.qualification_id,
        numerical_score=row.numerical_score,
        category=row.category,
        reason=row.reason,
        confidence=row.confidence,
        signals=dict(row.signals or {}),
        rubric_version=row.rubric_version,
        created_at=row.created_at,
    )
