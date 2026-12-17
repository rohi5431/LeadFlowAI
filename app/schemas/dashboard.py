"""Pydantic v2 schemas for dashboard overview, global activities, settings, and evaluations."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.lead import PaginationMeta


class ClassificationCountItem(BaseModel):
    """Count of leads grouped by classification tier."""

    category: str
    count: int


class SourceCountItem(BaseModel):
    """Count of leads grouped by ingestion channel."""

    source: str
    count: int


class QualificationTrendPoint(BaseModel):
    """Daily count of captured leads and completed qualifications."""

    date: str
    leads_captured: int
    qualifications_completed: int


class GlobalActivityItem(BaseModel):
    """Activity log record enriched with associated lead identity."""

    id: int
    lead_id: int
    lead_name: str | None = None
    lead_company: str | None = None
    event_type: str
    description: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class GlobalActivityListResponse(BaseModel):
    """Paginated global activity log response."""

    items: list[GlobalActivityItem]
    pagination: PaginationMeta


class DashboardOverviewResponse(BaseModel):
    """Aggregated operational KPIs and real DB-derived chart series."""

    total_leads: int
    hot_leads: int
    warm_leads: int
    cold_leads: int
    unscored_leads: int
    pending_human_reviews: int
    automated_actions_simulated: int
    classification_distribution: list[ClassificationCountItem]
    source_distribution: list[SourceCountItem]
    qualification_trends: list[QualificationTrendPoint]
    recent_activities: list[GlobalActivityItem]


class SanitizedSettingsResponse(BaseModel):
    """Read-only sanitized system configuration excluding secrets and DB credentials."""

    app_name: str
    app_version: str
    app_env: str
    database_backend: str
    llm_provider: str
    llm_model: str
    llm_api_key_configured: bool
    qualification_prompt_version: str
    scoring_rubric_version: str
    scoring_confidence_threshold: float
    max_automated_messages_per_lead: int
    follow_up_template_version: str
    simulation_mode: bool
    consultation_booking_configured: bool
    pricing_configured: bool


class EvaluationReportsResponse(BaseModel):
    """Verified Phase 5/6 evaluation artifacts served read-only for the Evaluation UI."""

    available: bool
    evaluation_mode: str | None = None
    live_evaluation_status: str
    dataset_summary: dict[str, Any] = Field(default_factory=dict)
    comparison: dict[str, Any] | None = None
    v1_failures: list[dict[str, Any]] = Field(default_factory=list)
    v2_failures: list[dict[str, Any]] = Field(default_factory=list)
    failure_analysis_markdown: str | None = None
    live_verification: dict[str, Any] | None = None
