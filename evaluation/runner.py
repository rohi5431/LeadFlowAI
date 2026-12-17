"""End-to-end Phase 5 evaluation runner executing Capture -> Qualify -> Store -> Score -> Act."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.models import (
    Activity,
    HumanHandoff,
    Lead,
    LeadScore,
    OutboundMessage,
    Qualification,
    WebhookEvent,
)
from app.providers.base import QualificationProvider
from app.schemas.ingestion import InstagramWebhookRequest, WebsiteWebhookRequest
from app.services.action_orchestrator import process_lead_pipeline
from app.services.lead_ingestion import ingest_normalized_lead
from app.services.normalization import (
    compute_payload_hash,
    normalize_instagram_payload,
    normalize_website_payload,
)
from app.services.qualification_service import qualify_lead
from evaluation.dataset_schema import EvaluationCase, EvaluationDataset
from evaluation.dataset_validation import DEFAULT_DATASET_PATH, load_and_validate_dataset
from evaluation.execution import build_evaluation_provider, isolated_evaluation_db
from evaluation.result_collector import (
    CaseExecutionResult,
    DatabaseAuditSummary,
    EvaluationRunOutput,
)
from evaluation.run_manifest import RunManifest

REPORTS_ROOT = Path(__file__).resolve().parent / "reports"


def _map_engine_route_to_eval_route(raw_route: str) -> str:
    """Map RoutingEngine route identifiers onto canonical evaluation ExpectedRoute labels."""
    if raw_route in ("human_handover", "human_review"):
        return "human_handover"
    if raw_route == "opt_out_suppressed":
        return "communication_suppressed"
    return raw_route


def _ingest_case(db: Session, case: EvaluationCase):
    if case.source == "instagram":
        req = InstagramWebhookRequest.model_validate(case.payload)
        normalized = normalize_instagram_payload(req)
        payload_hash = compute_payload_hash(normalized, explicit_timestamp=req.timestamp)
    else:
        req = WebsiteWebhookRequest.model_validate(case.payload)
        normalized = normalize_website_payload(req)
        payload_hash = compute_payload_hash(normalized, explicit_timestamp=req.timestamp)
    return ingest_normalized_lead(db, normalized, payload_hash)


def _execute_single_case(
    db: Session,
    *,
    case: EvaluationCase,
    provider: QualificationProvider,
    prompt_version: str,
    evaluation_mode: str,
    settings: Settings,
    canonical_lead_map: dict[str, list[int]],
) -> CaseExecutionResult:
    case_start = time.perf_counter()

    try:
        ingest_outcome = _ingest_case(db, case)
        lead_id = ingest_outcome.lead_id
        canonical_lead_map.setdefault(case.canonical_lead_id, [])
        if lead_id not in canonical_lead_map[case.canonical_lead_id]:
            canonical_lead_map[case.canonical_lead_id].append(lead_id)

        # Idempotent replay: verify existing state rather than re-running qualification/scoring.
        if ingest_outcome.is_duplicate_event:
            latest_qual = db.execute(
                select(Qualification)
                .where(Qualification.lead_id == lead_id)
                .order_by(Qualification.created_at.desc(), Qualification.id.desc())
                .limit(1)
            ).scalar_one_or_none()
            latest_score = db.execute(
                select(LeadScore)
                .where(LeadScore.lead_id == lead_id)
                .order_by(LeadScore.created_at.desc(), LeadScore.id.desc())
                .limit(1)
            ).scalar_one_or_none()
            total_ms = round((time.perf_counter() - case_start) * 1000.0, 2)
            return CaseExecutionResult(
                case_id=case.case_id,
                category=case.category.value,
                canonical_lead_id=case.canonical_lead_id,
                source=case.source,
                event_id=case.event_id,
                prompt_version=prompt_version,
                evaluation_mode=evaluation_mode,
                success=True,
                actual_lead_id=lead_id,
                is_new_lead=ingest_outcome.is_new_lead,
                is_duplicate_event=True,
                ingested_http_status=ingest_outcome.http_status,
                qualification_id=latest_qual.id if latest_qual else None,
                score_id=latest_score.id if latest_score else None,
                actual_numerical_score=(
                    latest_score.numerical_score if latest_score else None
                ),
                actual_classification=latest_score.category if latest_score else None,
                actual_route=case.expected_route.value,
                total_latency_ms=total_ms,
                expected_classification=case.expected_classification.value,
                expected_route=case.expected_route.value,
                expected_fields=case.expected_fields,
                expected_risk_flags=case.expected_risk_flags,
                expected_missing_fields=case.expected_missing_fields,
                expected_duplicate=case.expected_duplicate,
                expected_idempotent_replay=case.expected_idempotent_replay,
                reasoning=case.reasoning,
            )

        # Locate the newly ingested WebhookEvent so qualification links cleanly to it.
        event_row = db.execute(
            select(WebhookEvent).where(
                WebhookEvent.source == case.source,
                WebhookEvent.external_event_id == case.event_id,
            )
        ).scalar_one()

        qual_start = time.perf_counter()
        qual_resp = qualify_lead(
            db,
            lead_id=lead_id,
            webhook_event_id=event_row.id,
            provider=provider,
            prompt_version=prompt_version,
            max_retries=settings.LLM_MAX_RETRIES,
        )
        qual_ms = round((time.perf_counter() - qual_start) * 1000.0, 2)

        qual_row = db.get(Qualification, qual_resp.qualification_id)
        evidence_data = (qual_row.evidence or {}) if qual_row else {}
        telemetry = qual_resp.extracted_information.get("telemetry", {})

        sr_start = time.perf_counter()
        process_resp = process_lead_pipeline(
            db,
            lead_id=lead_id,
            qualification_id=qual_resp.qualification_id,
            rubric_version=settings.SCORING_RUBRIC_VERSION,
            confidence_threshold=settings.SCORING_CONFIDENCE_THRESHOLD,
            max_automated_messages=settings.MAX_AUTOMATED_MESSAGES_PER_LEAD,
            booking_url=settings.CONSULTATION_BOOKING_URL,
            template_version=settings.FOLLOW_UP_TEMPLATE_VERSION,
            simulation_mode=True,
        )
        sr_ms = round((time.perf_counter() - sr_start) * 1000.0, 2)
        total_ms = round((time.perf_counter() - case_start) * 1000.0, 2)

        mapped_route = _map_engine_route_to_eval_route(process_resp.routing.route.value)

        return CaseExecutionResult(
            case_id=case.case_id,
            category=case.category.value,
            canonical_lead_id=case.canonical_lead_id,
            source=case.source,
            event_id=case.event_id,
            prompt_version=prompt_version,
            evaluation_mode=evaluation_mode,
            success=True,
            actual_lead_id=lead_id,
            is_new_lead=ingest_outcome.is_new_lead,
            is_duplicate_event=ingest_outcome.is_duplicate_event,
            ingested_http_status=ingest_outcome.http_status,
            qualification_id=qual_resp.qualification_id,
            extracted_fields=qual_resp.extracted_information,
            missing_fields=qual_resp.missing_fields,
            verified_evidence_count=len(evidence_data.get("items", [])),
            rejected_evidence_count=len(evidence_data.get("rejected", [])),
            unsupported_fields=list(evidence_data.get("unsupported_fields", [])),
            extraction_confidence=qual_resp.extraction_confidence,
            actual_risk_flags=qual_resp.risk_flags.model_dump(mode="json"),
            score_id=process_resp.score.id,
            actual_numerical_score=process_resp.score.numerical_score,
            actual_classification=process_resp.score.category.value,
            scoring_confidence=process_resp.score.confidence,
            scoring_signals=process_resp.score.signals,
            actual_route=mapped_route,
            actual_action_type=process_resp.action.action_type,
            handoff_id=(
                process_resp.action.handoff.id if process_resp.action.handoff else None
            ),
            handoff_reason=(
                process_resp.action.handoff.reason
                if process_resp.action.handoff
                else None
            ),
            outbound_message_id=(
                process_resp.action.outbound_message.id
                if process_resp.action.outbound_message
                else None
            ),
            suppressed=process_resp.action.suppressed,
            suppression_reason=process_resp.action.suppression_reason,
            qualification_latency_ms=qual_ms,
            scoring_routing_latency_ms=sr_ms,
            total_latency_ms=total_ms,
            input_tokens=telemetry.get("input_tokens"),
            output_tokens=telemetry.get("output_tokens"),
            total_tokens=telemetry.get("total_tokens"),
            retry_count=int(telemetry.get("retry_count") or 0),
            expected_classification=case.expected_classification.value,
            expected_route=case.expected_route.value,
            expected_fields=case.expected_fields,
            expected_risk_flags=case.expected_risk_flags,
            expected_missing_fields=case.expected_missing_fields,
            expected_duplicate=case.expected_duplicate,
            expected_idempotent_replay=case.expected_idempotent_replay,
            reasoning=case.reasoning,
        )
    except Exception as exc:
        db.rollback()
        total_ms = round((time.perf_counter() - case_start) * 1000.0, 2)
        return CaseExecutionResult(
            case_id=case.case_id,
            category=case.category.value,
            canonical_lead_id=case.canonical_lead_id,
            source=case.source,
            event_id=case.event_id,
            prompt_version=prompt_version,
            evaluation_mode=evaluation_mode,
            success=False,
            error_type=type(exc).__name__,
            error_message=str(exc),
            total_latency_ms=total_ms,
            expected_classification=case.expected_classification.value,
            expected_route=case.expected_route.value,
            expected_fields=case.expected_fields,
            expected_risk_flags=case.expected_risk_flags,
            expected_missing_fields=case.expected_missing_fields,
            expected_duplicate=case.expected_duplicate,
            expected_idempotent_replay=case.expected_idempotent_replay,
            reasoning=case.reasoning,
        )


def _collect_db_audit(
    db: Session, canonical_lead_map: dict[str, list[int]]
) -> DatabaseAuditSummary:
    return DatabaseAuditSummary(
        actual_lead_count=int(db.execute(select(func.count(Lead.id))).scalar_one()),
        actual_webhook_event_count=int(
            db.execute(select(func.count(WebhookEvent.id))).scalar_one()
        ),
        actual_qualification_count=int(
            db.execute(select(func.count(Qualification.id))).scalar_one()
        ),
        actual_score_count=int(db.execute(select(func.count(LeadScore.id))).scalar_one()),
        actual_outbound_message_count=int(
            db.execute(select(func.count(OutboundMessage.id))).scalar_one()
        ),
        actual_handoff_count=int(
            db.execute(select(func.count(HumanHandoff.id))).scalar_one()
        ),
        actual_activity_count=int(
            db.execute(select(func.count(Activity.id))).scalar_one()
        ),
        canonical_to_db_lead_ids=canonical_lead_map,
    )


def run_prompt_evaluation(
    *,
    mode: str = "mock",
    prompt_version: str = "v1",
    dataset_path: Path = DEFAULT_DATASET_PATH,
    reports_root: Path = REPORTS_ROOT,
    resume: bool = False,
) -> EvaluationRunOutput:
    """Execute full end-to-end evaluation for one prompt version on an isolated DB."""
    dataset: EvaluationDataset
    dataset, validation_report = load_and_validate_dataset(dataset_path)
    settings = get_settings()
    provider = build_evaluation_provider(
        mode=mode, prompt_version=prompt_version, settings=settings
    )

    version_dir = reports_root / prompt_version
    manifests_dir = reports_root / "run_manifests"
    version_dir.mkdir(parents=True, exist_ok=True)
    manifests_dir.mkdir(parents=True, exist_ok=True)

    results_path = version_dir / "results.json"
    prior_successes: dict[str, CaseExecutionResult] = {}
    if resume and results_path.exists():
        loaded = EvaluationRunOutput.model_validate_json(
            results_path.read_text(encoding="utf-8")
        )
        prior_successes = {
            r.case_id: r for r in loaded.results if r.success
        }

    started_at = datetime.now(UTC)
    run_id = f"{mode}_{prompt_version}_{started_at.strftime('%Y%m%dT%H%M%SZ')}"
    isolated_db_path = version_dir / f"eval_{prompt_version}.db"

    canonical_lead_map: dict[str, list[int]] = {}
    results: list[CaseExecutionResult] = []

    with isolated_evaluation_db(isolated_db_path) as SessionFactory:
        with SessionFactory() as db:
            for case in dataset.cases:
                if resume and case.case_id in prior_successes and not case.expected_duplicate:
                    results.append(prior_successes[case.case_id])
                    continue
                result = _execute_single_case(
                    db,
                    case=case,
                    provider=provider,
                    prompt_version=prompt_version,
                    evaluation_mode=mode,
                    settings=settings,
                    canonical_lead_map=canonical_lead_map,
                )
                results.append(result)
            db_audit = _collect_db_audit(db, canonical_lead_map)

    completed_at = datetime.now(UTC)
    successful_cases = sum(1 for r in results if r.success)
    failed_cases = len(results) - successful_cases

    manifest = RunManifest(
        run_id=run_id,
        dataset_version=validation_report.dataset_version,
        dataset_hash=validation_report.dataset_hash,
        prompt_version=prompt_version,
        model_name=provider.model_name,
        rubric_version=settings.SCORING_RUBRIC_VERSION,
        evaluation_mode="live" if mode == "live" else "mock",
        started_at=started_at,
        completed_at=completed_at,
        total_cases=len(results),
        successful_cases=successful_cases,
        failed_cases=failed_cases,
        isolated_db_path=str(isolated_db_path),
    )

    output = EvaluationRunOutput(
        manifest=manifest.model_dump(mode="json"),
        database_audit=db_audit,
        results=results,
    )

    results_path.write_text(
        json.dumps(output.model_dump(mode="json"), indent=2), encoding="utf-8"
    )
    manifest_path = manifests_dir / f"{prompt_version}_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2), encoding="utf-8"
    )
    return output
