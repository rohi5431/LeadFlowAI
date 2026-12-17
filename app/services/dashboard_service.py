"""Read-only services powering the LeadFlow AI SaaS dashboard and evaluation views."""

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.database.models import (
    Activity,
    HumanHandoff,
    Lead,
    LeadScore,
    OutboundMessage,
    Qualification,
)
from app.schemas.dashboard import (
    ClassificationCountItem,
    DashboardOverviewResponse,
    EvaluationReportsResponse,
    GlobalActivityItem,
    GlobalActivityListResponse,
    QualificationTrendPoint,
    SanitizedSettingsResponse,
    SourceCountItem,
)
from app.schemas.lead import PaginationMeta

_REPO_ROOT = Path(__file__).resolve().parents[2]
_EVALUATION_ROOT = _REPO_ROOT / "evaluation"
_REPORTS_ROOT = _EVALUATION_ROOT / "reports"


def _activity_items_with_leads(
    db: Session, activities: list[Activity]
) -> list[GlobalActivityItem]:
    lead_ids = sorted({item.lead_id for item in activities})
    lead_map: dict[int, Lead] = {}
    if lead_ids:
        leads = db.execute(select(Lead).where(Lead.id.in_(lead_ids))).scalars().all()
        lead_map = {lead.id: lead for lead in leads}

    return [
        GlobalActivityItem(
            id=act.id,
            lead_id=act.lead_id,
            lead_name=lead_map[act.lead_id].name if act.lead_id in lead_map else None,
            lead_company=lead_map[act.lead_id].company if act.lead_id in lead_map else None,
            event_type=act.event_type,
            description=act.description,
            metadata=dict(act.event_metadata or {}),
            created_at=act.created_at,
        )
        for act in activities
    ]


def get_dashboard_overview(db: Session) -> DashboardOverviewResponse:
    """Compute real database KPIs, distributions, daily trends, and recent activities."""
    total_leads = int(db.execute(select(func.count(Lead.id))).scalar_one())

    latest_score_id_sq = (
        select(
            LeadScore.lead_id.label("lead_id"),
            func.max(LeadScore.id).label("max_score_id"),
        )
        .group_by(LeadScore.lead_id)
        .subquery()
    )
    latest_score_rows = db.execute(
        select(LeadScore.category, func.count(LeadScore.id))
        .join(latest_score_id_sq, LeadScore.id == latest_score_id_sq.c.max_score_id)
        .group_by(LeadScore.category)
    ).all()
    category_counts = {str(cat).lower(): int(cnt) for cat, cnt in latest_score_rows}

    hot_leads = category_counts.get("hot", 0)
    warm_leads = category_counts.get("warm", 0)
    cold_leads = category_counts.get("cold", 0)
    scored_total = hot_leads + warm_leads + cold_leads
    unscored_leads = max(0, total_leads - scored_total)

    pending_reviews = int(
        db.execute(
            select(func.count(HumanHandoff.id)).where(
                HumanHandoff.status.in_(("pending", "in_review"))
            )
        ).scalar_one()
    )

    automated_simulated = int(
        db.execute(
            select(func.count(OutboundMessage.id)).where(
                OutboundMessage.delivery_status == "simulated"
            )
        ).scalar_one()
    )

    source_rows = db.execute(
        select(Lead.primary_source, func.count(Lead.id))
        .group_by(Lead.primary_source)
        .order_by(Lead.primary_source.asc())
    ).all()
    source_distribution = [
        SourceCountItem(source=str(src), count=int(cnt)) for src, cnt in source_rows
    ]

    classification_distribution = [
        ClassificationCountItem(category="Hot", count=hot_leads),
        ClassificationCountItem(category="Warm", count=warm_leads),
        ClassificationCountItem(category="Cold", count=cold_leads),
        ClassificationCountItem(category="Unscored", count=unscored_leads),
    ]

    # Build genuine daily trend series from persisted Lead and Qualification timestamps.
    lead_dates = db.execute(select(Lead.created_at)).scalars().all()
    qual_dates = db.execute(select(Qualification.created_at)).scalars().all()
    lead_by_day: dict[str, int] = defaultdict(int)
    qual_by_day: dict[str, int] = defaultdict(int)
    for dt in lead_dates:
        if dt is not None:
            lead_by_day[dt.date().isoformat()] += 1
    for dt in qual_dates:
        if dt is not None:
            qual_by_day[dt.date().isoformat()] += 1
    all_days = sorted(set(lead_by_day.keys()) | set(qual_by_day.keys()))
    trends = [
        QualificationTrendPoint(
            date=day,
            leads_captured=lead_by_day[day],
            qualifications_completed=qual_by_day[day],
        )
        for day in all_days[-30:]
    ]

    recent_rows = (
        db.execute(
            select(Activity)
            .order_by(Activity.created_at.desc(), Activity.id.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )

    return DashboardOverviewResponse(
        total_leads=total_leads,
        hot_leads=hot_leads,
        warm_leads=warm_leads,
        cold_leads=cold_leads,
        unscored_leads=unscored_leads,
        pending_human_reviews=pending_reviews,
        automated_actions_simulated=automated_simulated,
        classification_distribution=classification_distribution,
        source_distribution=source_distribution,
        qualification_trends=trends,
        recent_activities=_activity_items_with_leads(db, list(recent_rows)),
    )


def list_global_activities(
    db: Session,
    *,
    limit: int = 30,
    offset: int = 0,
    event_type: str | None = None,
    lead_id: int | None = None,
    search: str | None = None,
) -> GlobalActivityListResponse:
    """List global chronological activities with optional filters."""
    filters = []
    if event_type is not None and event_type.strip():
        filters.append(Activity.event_type == event_type.strip())
    if lead_id is not None:
        filters.append(Activity.lead_id == lead_id)
    if search is not None and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Activity.description.ilike(term),
                Activity.event_type.ilike(term),
            )
        )

    total = int(db.execute(select(func.count(Activity.id)).where(*filters)).scalar_one())
    rows = (
        db.execute(
            select(Activity)
            .where(*filters)
            .order_by(Activity.created_at.desc(), Activity.id.desc())
            .offset(offset)
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return GlobalActivityListResponse(
        items=_activity_items_with_leads(db, list(rows)),
        pagination=PaginationMeta(total=total, limit=limit, offset=offset),
    )


def get_sanitized_settings(settings: Settings) -> SanitizedSettingsResponse:
    """Return read-only sanitized settings metadata without leaking secrets or URLs."""
    return SanitizedSettingsResponse(
        app_name=settings.APP_NAME,
        app_version=settings.APP_VERSION,
        app_env=settings.APP_ENV,
        database_backend=settings.database_backend,
        llm_provider=settings.LLM_PROVIDER,
        llm_model=settings.LLM_MODEL,
        llm_api_key_configured=settings.LLM_API_KEY is not None,
        qualification_prompt_version=settings.QUALIFICATION_PROMPT_VERSION,
        scoring_rubric_version=settings.SCORING_RUBRIC_VERSION,
        scoring_confidence_threshold=settings.SCORING_CONFIDENCE_THRESHOLD,
        max_automated_messages_per_lead=settings.MAX_AUTOMATED_MESSAGES_PER_LEAD,
        follow_up_template_version=settings.FOLLOW_UP_TEMPLATE_VERSION,
        simulation_mode=settings.SIMULATION_MODE,
        consultation_booking_configured=settings.CONSULTATION_BOOKING_URL is not None,
        pricing_configured=(
            settings.LLM_INPUT_COST_PER_1M_TOKENS is not None
            and settings.LLM_OUTPUT_COST_PER_1M_TOKENS is not None
        ),
    )


def _read_json_if_exists(path: Path) -> Any | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def get_evaluation_reports(settings: Settings) -> EvaluationReportsResponse:
    """Load persisted Phase 5/6 evaluation report artifacts safely for the dashboard."""
    dataset_path = _EVALUATION_ROOT / "dataset.json"
    comparison_path = _REPORTS_ROOT / "comparison" / "comparison.json"
    v1_failures_path = _REPORTS_ROOT / "v1" / "failures.json"
    v2_failures_path = _REPORTS_ROOT / "v2" / "failures.json"
    failure_md_path = _REPORTS_ROOT / "comparison" / "failure_analysis.md"

    dataset_summary: dict[str, Any] = {}
    dataset_json = _read_json_if_exists(dataset_path)
    if isinstance(dataset_json, dict):
        cases = dataset_json.get("cases", [])
        cat_counts: dict[str, int] = defaultdict(int)
        canonical_ids: set[str] = set()
        for item in cases:
            if isinstance(item, dict):
                cat_counts[str(item.get("category", "unknown"))] += 1
                if item.get("canonical_lead_id"):
                    canonical_ids.add(str(item["canonical_lead_id"]))
        dataset_summary = {
            "dataset_version": dataset_json.get("dataset_version"),
            "total_cases": len(cases),
            "unique_canonical_leads": len(canonical_ids),
            "category_counts": dict(sorted(cat_counts.items())),
        }

    comparison = _read_json_if_exists(comparison_path)
    v1_failures = _read_json_if_exists(v1_failures_path) or []
    v2_failures = _read_json_if_exists(v2_failures_path) or []
    failure_md = (
        failure_md_path.read_text(encoding="utf-8") if failure_md_path.exists() else None
    )
    live_verification = _read_json_if_exists(_REPORTS_ROOT / "live_verification.json")

    default_live_status = (
        "sample_completed"
        if isinstance(live_verification, dict)
        else ("ready_to_run" if settings.LLM_API_KEY is not None else "pending_credentials")
    )

    if not isinstance(comparison, dict):
        return EvaluationReportsResponse(
            available=False,
            evaluation_mode=None,
            live_evaluation_status=default_live_status,
            dataset_summary=dataset_summary,
            comparison=None,
            v1_failures=[],
            v2_failures=[],
            failure_analysis_markdown=None,
            live_verification=live_verification if isinstance(live_verification, dict) else None,
        )

    eval_mode = str(comparison.get("evaluation_mode", "mock")).lower()
    live_status = "completed" if eval_mode == "live" else default_live_status
    return EvaluationReportsResponse(
        available=True,
        evaluation_mode=eval_mode,
        live_evaluation_status=live_status,
        dataset_summary=dataset_summary,
        comparison=comparison,
        v1_failures=v1_failures if isinstance(v1_failures, list) else [],
        v2_failures=v2_failures if isinstance(v2_failures, list) else [],
        failure_analysis_markdown=failure_md,
        live_verification=live_verification if isinstance(live_verification, dict) else None,
    )
