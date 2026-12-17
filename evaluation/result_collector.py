"""Structured per-case result schemas and database state snapshots."""

from typing import Any

from pydantic import BaseModel, Field


class CaseExecutionResult(BaseModel):
    """Observed end-to-end outcome for a single evaluation dataset case."""

    case_id: str
    category: str
    canonical_lead_id: str
    source: str
    event_id: str
    prompt_version: str
    evaluation_mode: str

    success: bool = True
    error_type: str | None = None
    error_message: str | None = None

    # Ingestion / Identity / Idempotency
    actual_lead_id: int | None = None
    is_new_lead: bool | None = None
    is_duplicate_event: bool | None = None
    ingested_http_status: int | None = None

    # Qualification / Extraction / Evidence
    qualification_id: int | None = None
    extracted_fields: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    verified_evidence_count: int = 0
    rejected_evidence_count: int = 0
    unsupported_fields: list[str] = Field(default_factory=list)
    extraction_confidence: float | None = None
    actual_risk_flags: dict[str, bool] = Field(default_factory=dict)

    # Scoring & Routing
    score_id: int | None = None
    actual_numerical_score: int | None = None
    actual_classification: str | None = None
    scoring_confidence: float | None = None
    scoring_signals: dict[str, Any] = Field(default_factory=dict)
    actual_route: str | None = None
    actual_action_type: str | None = None
    handoff_id: int | None = None
    handoff_reason: str | None = None
    outbound_message_id: int | None = None
    suppressed: bool = False
    suppression_reason: str | None = None

    # Timing & Usage
    qualification_latency_ms: float = 0.0
    scoring_routing_latency_ms: float = 0.0
    total_latency_ms: float = 0.0
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    retry_count: int = 0

    # Ground-truth comparison anchors
    expected_classification: str
    expected_route: str
    expected_fields: dict[str, Any] = Field(default_factory=dict)
    expected_risk_flags: dict[str, bool] = Field(default_factory=dict)
    expected_missing_fields: list[str] = Field(default_factory=list)
    expected_duplicate: bool = False
    expected_idempotent_replay: bool = False
    reasoning: str


class DatabaseAuditSummary(BaseModel):
    """Actual database record counts observed after replaying the full dataset."""

    actual_lead_count: int
    actual_webhook_event_count: int
    actual_qualification_count: int
    actual_score_count: int
    actual_outbound_message_count: int
    actual_handoff_count: int
    actual_activity_count: int
    canonical_to_db_lead_ids: dict[str, list[int]] = Field(default_factory=dict)


class EvaluationRunOutput(BaseModel):
    """Complete output persisted to results.json for one prompt version."""

    manifest: dict[str, Any]
    database_audit: DatabaseAuditSummary
    results: list[CaseExecutionResult]
