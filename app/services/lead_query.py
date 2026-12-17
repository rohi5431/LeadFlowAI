"""Read-only CRM query services for leads, activities, and incoming messages."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ResourceNotFoundError
from app.database.models import Activity, Lead, LeadScore, Qualification, WebhookEvent
from app.schemas.lead import (
    ActivityResponse,
    IncomingMessageResponse,
    LeadActivityListResponse,
    LeadListResponse,
    LeadMessageListResponse,
    LeadSummary,
    PaginationMeta,
)


def _require_lead(db: Session, lead_id: int) -> Lead:
    """Fetch a lead by ID or raise ResourceNotFoundError."""
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise ResourceNotFoundError(f"Lead {lead_id} was not found.")
    return lead


def _build_lead_summary(
    lead: Lead,
    qual: Qualification | None,
    score: LeadScore | None,
) -> LeadSummary:
    timeline_display: str | None = qual.timeline if qual else None
    if qual and not timeline_display and isinstance(qual.extracted_fields, dict):
        tl_obj = qual.extracted_fields.get("timeline")
        if isinstance(tl_obj, dict):
            norm_tl = tl_obj.get("normalized_timeline")
            if norm_tl and norm_tl != "unknown":
                timeline_display = str(norm_tl)

    return LeadSummary(
        id=lead.id,
        name=lead.name,
        email=lead.email,
        normalized_email=lead.normalized_email,
        phone=lead.phone,
        normalized_phone=lead.normalized_phone,
        company=lead.company,
        primary_source=lead.primary_source,
        status=lead.status,
        owner=lead.owner,
        created_at=lead.created_at,
        updated_at=lead.updated_at,
        requirement=qual.need if qual else None,
        budget_amount=(
            str(qual.budget_amount) if qual and qual.budget_amount is not None else None
        ),
        currency=qual.currency if qual else None,
        timeline=timeline_display,
        classification=score.category if score else None,
        numerical_score=score.numerical_score if score else None,
    )


def _load_latest_qual_and_score_maps(
    db: Session, lead_ids: list[int]
) -> tuple[dict[int, Qualification], dict[int, LeadScore]]:
    """Bulk-load the latest Qualification and LeadScore per lead ID without N+1 queries."""
    if not lead_ids:
        return {}, {}

    latest_qual_ids = (
        select(func.max(Qualification.id).label("max_id"))
        .where(Qualification.lead_id.in_(lead_ids))
        .group_by(Qualification.lead_id)
        .subquery()
    )
    quals = (
        db.execute(
            select(Qualification).where(Qualification.id.in_(select(latest_qual_ids.c.max_id)))
        )
        .scalars()
        .all()
    )

    latest_score_ids = (
        select(func.max(LeadScore.id).label("max_id"))
        .where(LeadScore.lead_id.in_(lead_ids))
        .group_by(LeadScore.lead_id)
        .subquery()
    )
    scores = (
        db.execute(
            select(LeadScore).where(LeadScore.id.in_(select(latest_score_ids.c.max_id)))
        )
        .scalars()
        .all()
    )

    return ({q.lead_id: q for q in quals}, {s.lead_id: s for s in scores})


def list_leads(
    db: Session,
    *,
    limit: int = 20,
    offset: int = 0,
    source: str | None = None,
    status: str | None = None,
    search: str | None = None,
    classification: str | None = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
) -> LeadListResponse:
    """Return a paginated, deterministically ordered list of enriched CRM leads."""
    latest_score_id_sq = (
        select(
            LeadScore.lead_id.label("lead_id"),
            func.max(LeadScore.id).label("max_score_id"),
        )
        .group_by(LeadScore.lead_id)
        .subquery()
    )
    latest_score_sq = (
        select(
            LeadScore.lead_id.label("lead_id"),
            LeadScore.category.label("category"),
            LeadScore.numerical_score.label("numerical_score"),
        )
        .join(
            latest_score_id_sq,
            LeadScore.id == latest_score_id_sq.c.max_score_id,
        )
        .subquery()
    )

    filters = []
    if source is not None and source.strip():
        filters.append(Lead.primary_source == source.strip().lower())
    if status is not None and status.strip():
        filters.append(Lead.status == status.strip().lower())
    if search is not None and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Lead.name.ilike(term),
                Lead.company.ilike(term),
                Lead.email.ilike(term),
            )
        )
    if classification is not None and classification.strip():
        cls_clean = classification.strip().lower()
        if cls_clean == "unscored":
            filters.append(latest_score_sq.c.category.is_(None))
        else:
            filters.append(latest_score_sq.c.category == cls_clean)

    count_stmt = (
        select(func.count(Lead.id))
        .select_from(Lead)
        .outerjoin(latest_score_sq, Lead.id == latest_score_sq.c.lead_id)
        .where(*filters)
    )
    total = int(db.execute(count_stmt).scalar_one())

    desc_order = sort_order.strip().lower() != "asc"
    sort_key = sort_by.strip().lower()
    if sort_key == "name":
        primary_col = func.coalesce(Lead.name, "")
    elif sort_key == "status":
        primary_col = Lead.status
    elif sort_key == "score":
        primary_col = func.coalesce(latest_score_sq.c.numerical_score, -1)
    else:
        primary_col = Lead.created_at

    order_expr = (
        (primary_col.desc(), Lead.id.desc())
        if desc_order
        else (primary_col.asc(), Lead.id.asc())
    )

    items_stmt = (
        select(Lead)
        .outerjoin(latest_score_sq, Lead.id == latest_score_sq.c.lead_id)
        .where(*filters)
        .order_by(*order_expr)
        .offset(offset)
        .limit(limit)
    )
    leads = db.execute(items_stmt).scalars().all()
    qual_map, score_map = _load_latest_qual_and_score_maps(
        db, [lead.id for lead in leads]
    )

    return LeadListResponse(
        items=[
            _build_lead_summary(lead, qual_map.get(lead.id), score_map.get(lead.id))
            for lead in leads
        ],
        pagination=PaginationMeta(total=total, limit=limit, offset=offset),
    )


def get_lead_detail(db: Session, lead_id: int) -> LeadSummary:
    """Return enriched CRM details for a single lead."""
    lead = _require_lead(db, lead_id)
    qual_map, score_map = _load_latest_qual_and_score_maps(db, [lead.id])
    return _build_lead_summary(lead, qual_map.get(lead.id), score_map.get(lead.id))


def get_lead_activities(db: Session, lead_id: int) -> LeadActivityListResponse:
    """Return chronological activity history for a lead."""
    _require_lead(db, lead_id)
    stmt = (
        select(Activity)
        .where(Activity.lead_id == lead_id)
        .order_by(Activity.created_at.asc(), Activity.id.asc())
    )
    activities = db.execute(stmt).scalars().all()
    return LeadActivityListResponse(
        lead_id=lead_id,
        items=[ActivityResponse.model_validate(item) for item in activities],
    )


def get_lead_messages(db: Session, lead_id: int) -> LeadMessageListResponse:
    """Return incoming enquiry messages stored on webhook events for a lead."""
    _require_lead(db, lead_id)
    stmt = (
        select(WebhookEvent)
        .where(WebhookEvent.lead_id == lead_id)
        .order_by(WebhookEvent.received_at.asc(), WebhookEvent.id.asc())
    )
    events = db.execute(stmt).scalars().all()
    return LeadMessageListResponse(
        lead_id=lead_id,
        items=[IncomingMessageResponse.model_validate(event) for event in events],
    )
