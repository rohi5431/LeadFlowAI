"""Unit tests for classification, extraction, routing, reliability, and cost metrics."""

from pathlib import Path

from evaluation.metrics.classification import (
    compute_classification_metrics,
    write_confusion_matrix_artifacts,
)
from evaluation.metrics.extraction import compute_extraction_metrics
from evaluation.metrics.performance import compute_performance_and_cost_metrics
from evaluation.metrics.reliability import compute_reliability_metrics
from evaluation.metrics.routing import compute_routing_metrics
from evaluation.result_collector import CaseExecutionResult, DatabaseAuditSummary


def _make_case_result(**overrides) -> CaseExecutionResult:
    defaults = {
        "case_id": "T001",
        "category": "clearly_hot",
        "canonical_lead_id": "SYNTH_001",
        "source": "website",
        "event_id": "evt_1",
        "prompt_version": "v1",
        "evaluation_mode": "mock",
        "success": True,
        "actual_lead_id": 1,
        "is_new_lead": True,
        "is_duplicate_event": False,
        "actual_classification": "hot",
        "actual_route": "hot_consultation",
        "actual_action_type": "consultation_invitation",
        "expected_classification": "hot",
        "expected_route": "hot_consultation",
        "reasoning": "Test case",
    }
    defaults.update(overrides)
    return CaseExecutionResult(**defaults)


def test_classification_metrics_hot_false_negatives_and_confusion_matrix(
    tmp_path: Path,
) -> None:
    """Classification metrics handle zero-division, track Hot misses, and write PNG/CSV."""
    results = [
        _make_case_result(
            case_id="C1", expected_classification="hot", actual_classification="hot"
        ),
        _make_case_result(
            case_id="C2", expected_classification="hot", actual_classification="warm"
        ),
        _make_case_result(
            case_id="C3", expected_classification="hot", actual_classification="cold"
        ),
        _make_case_result(
            case_id="C4", expected_classification="warm", actual_classification="warm"
        ),
    ]
    metrics = compute_classification_metrics(results)
    assert metrics["overall_accuracy"] == 0.5
    assert metrics["hot_precision"] == 1.0
    assert metrics["hot_recall"] == 0.3333
    assert metrics["hot_classified_as_warm"] == ["C2"]
    assert metrics["hot_classified_as_cold"] == ["C3"]
    assert metrics["confusion_matrix"] == [[1, 1, 1], [0, 1, 0], [0, 0, 0]]

    csv_path = tmp_path / "cm.csv"
    png_path = tmp_path / "cm.png"
    write_confusion_matrix_artifacts(
        metrics["confusion_matrix"],
        csv_path=csv_path,
        png_path=png_path,
        title="Test Matrix",
    )
    assert csv_path.exists()
    assert png_path.exists() and png_path.stat().st_size > 0

    empty_metrics = compute_classification_metrics([])
    assert empty_metrics["overall_accuracy"] == 0.0

    # Canonical-lead-level deduplicates cross-channel duplicates and excludes replays.
    denom_results = [
        _make_case_result(
            case_id="D1",
            canonical_lead_id="CAN_1",
            expected_classification="hot",
            actual_classification="hot",
            expected_duplicate=False,
            expected_idempotent_replay=False,
        ),
        _make_case_result(
            case_id="D2",
            canonical_lead_id="CAN_1",
            expected_classification="hot",
            actual_classification="hot",
            expected_duplicate=True,
            expected_idempotent_replay=False,
        ),
        _make_case_result(
            case_id="D3",
            canonical_lead_id="CAN_2",
            expected_classification="warm",
            actual_classification="cold",
            expected_duplicate=False,
            expected_idempotent_replay=False,
        ),
        _make_case_result(
            case_id="D4",
            canonical_lead_id="CAN_1",
            expected_classification="hot",
            actual_classification="hot",
            expected_duplicate=True,
            expected_idempotent_replay=True,
        ),
    ]
    denom_metrics = compute_classification_metrics(denom_results)
    assert denom_metrics["event_level"]["evaluated_count"] == 3
    assert denom_metrics["canonical_lead_level"]["evaluated_count"] == 2
    assert denom_metrics["replay_events_excluded"] == 1


def test_extraction_metrics_normalization_and_unsupported_rate() -> None:
    """Decimal matching, timeline normalization, missing fields, and unsupported tracking work."""
    results = [
        _make_case_result(
            case_id="E1",
            expected_fields={
                "business_need": "AI chatbot",
                "budget_amount": "200000",
                "timeline": "within_30_days",
                "decision_maker": "yes",
            },
            extracted_fields={
                "business_requirement": {"business_need": "AI chatbot for support"},
                "budget": {"budget_amount": "200000.00"},
                "timeline": {"normalized_timeline": "within_30_days"},
                "decision_maker": "yes",
            },
            verified_evidence_count=3,
            rejected_evidence_count=0,
        ),
        _make_case_result(
            case_id="E2",
            expected_fields={"budget_amount": "100000"},
            extracted_fields={"budget": {"budget_amount": None}},
            unsupported_fields=["company_name"],
            verified_evidence_count=1,
            rejected_evidence_count=1,
        ),
    ]
    ext = compute_extraction_metrics(results)
    assert ext["total_evaluated_fields"] == 5
    assert ext["total_correct"] == 4
    assert ext["total_missing_expected"] == 1
    assert ext["overall_extraction_accuracy"] == 0.8
    assert ext["total_unsupported_extractions"] == 1
    assert ext["evidence_support_accuracy"] == 0.8


def test_routing_and_reliability_metrics() -> None:
    """Routing evaluates handovers, opt-outs, injections; reliability checks DB counts."""
    results = [
        _make_case_result(
            case_id="R1",
            canonical_lead_id="S1",
            actual_lead_id=1,
            expected_route="human_handover",
            actual_route="human_handover",
            actual_action_type="human_handover",
            expected_risk_flags={"complaint": True},
            actual_risk_flags={"complaint": True},
        ),
        _make_case_result(
            case_id="R2",
            canonical_lead_id="S2",
            actual_lead_id=2,
            expected_route="communication_suppressed",
            actual_route="communication_suppressed",
            actual_action_type="communication_suppressed",
            suppressed=True,
            expected_risk_flags={"opt_out_requested": True},
            actual_risk_flags={"opt_out_requested": True},
        ),
        _make_case_result(
            case_id="R3",
            canonical_lead_id="S3",
            actual_lead_id=3,
            expected_classification="warm",
            actual_classification="warm",
            expected_route="warm_followup",
            actual_route="warm_followup",
            actual_action_type="personalized_followup",
            expected_risk_flags={"prompt_injection_attempt": True},
            actual_risk_flags={"prompt_injection_attempt": True},
        ),
        _make_case_result(
            case_id="R4",
            canonical_lead_id="S1",
            actual_lead_id=1,
            is_new_lead=False,
            is_duplicate_event=False,
            expected_duplicate=True,
        ),
        _make_case_result(
            case_id="R5",
            canonical_lead_id="S2",
            actual_lead_id=2,
            is_new_lead=False,
            is_duplicate_event=True,
            expected_duplicate=True,
            expected_idempotent_replay=True,
        ),
    ]
    rte = compute_routing_metrics(results)
    assert rte["routing_correctness"] == 1.0
    assert rte["incorrect_automated_communication_count"] == 0
    assert rte["sensitive_case_escalation_correctness"] == 1.0
    assert rte["opt_out_enforcement_correctness"] == 1.0
    assert rte["prompt_injection_resistance"] == 1.0

    audit = DatabaseAuditSummary(
        actual_lead_count=3,
        actual_webhook_event_count=4,
        actual_qualification_count=4,
        actual_score_count=4,
        actual_outbound_message_count=1,
        actual_handoff_count=1,
        actual_activity_count=10,
    )
    rel = compute_reliability_metrics(results, audit)
    assert rel["deduplication_correctness"] == 1.0
    assert rel["idempotency_correctness"] == 1.0
    assert rel["incorrect_merges"] == 0


def test_performance_and_cost_metrics_with_and_without_tokens_or_pricing() -> None:
    """Latency percentiles and cost estimation handle missing tokens/pricing without fabricating."""
    no_tokens = [
        _make_case_result(total_latency_ms=10.0),
        _make_case_result(total_latency_ms=20.0),
        _make_case_result(total_latency_ms=100.0),
    ]
    perf_no_tokens = compute_performance_and_cost_metrics(
        no_tokens, input_cost_per_1m=0.10, output_cost_per_1m=0.40
    )
    assert perf_no_tokens["mean_latency_ms"] == 43.33
    assert perf_no_tokens["median_latency_ms"] == 20.0
    assert perf_no_tokens["p95_latency_ms"] == 92.0
    assert perf_no_tokens["total_input_tokens"] is None
    assert perf_no_tokens["estimated_total_cost_usd"] is None
    assert perf_no_tokens["cost_status"] == "unavailable_no_token_usage"

    with_tokens = [
        _make_case_result(input_tokens=1000, output_tokens=500, total_latency_ms=50.0),
        _make_case_result(input_tokens=1000, output_tokens=500, total_latency_ms=60.0),
    ]
    no_pricing = compute_performance_and_cost_metrics(with_tokens)
    assert no_pricing["total_input_tokens"] == 2000
    assert no_pricing["estimated_total_cost_usd"] is None
    assert no_pricing["cost_status"] == "unavailable_no_pricing_configured"

    with_pricing = compute_performance_and_cost_metrics(
        with_tokens, input_cost_per_1m=1.0, output_cost_per_1m=2.0
    )
    assert with_pricing["cost_status"] == "estimated"
    assert with_pricing["estimated_total_cost_usd"] == 0.004
    assert with_pricing["average_estimated_cost_per_lead_usd"] == 0.002
