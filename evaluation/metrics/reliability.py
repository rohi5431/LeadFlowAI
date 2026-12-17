"""Deduplication, webhook idempotency, and database-level reliability metrics."""

from typing import Any

from evaluation.result_collector import CaseExecutionResult, DatabaseAuditSummary


def compute_reliability_metrics(
    results: list[CaseExecutionResult],
    db_audit: DatabaseAuditSummary,
) -> dict[str, Any]:
    """Verify identity resolution, replay idempotency, and persisted DB record counts."""
    non_duplicate_cases = [r for r in results if not r.expected_duplicate]
    identity_dup_cases = [
        r for r in results if r.expected_duplicate and not r.expected_idempotent_replay
    ]
    replay_cases = [r for r in results if r.expected_idempotent_replay]

    # Map each canonical_lead_id's initial DB lead_id from the first non-duplicate case.
    initial_lead_by_canonical: dict[str, int] = {}
    for r in non_duplicate_cases:
        if r.actual_lead_id is not None:
            initial_lead_by_canonical[r.canonical_lead_id] = r.actual_lead_id

    correct_identity_resolutions = sum(
        1
        for r in identity_dup_cases
        if r.success
        and r.is_new_lead is False
        and r.is_duplicate_event is False
        and r.actual_lead_id is not None
        and r.actual_lead_id == initial_lead_by_canonical.get(r.canonical_lead_id)
    )

    # Verify non-duplicate unique leads did NOT accidentally merge with one another.
    distinct_db_leads_for_unique = len(
        {r.actual_lead_id for r in non_duplicate_cases if r.actual_lead_id is not None}
    )
    incorrect_merges = max(0, len(non_duplicate_cases) - distinct_db_leads_for_unique)

    correct_replays = sum(
        1
        for r in replay_cases
        if r.success
        and r.is_duplicate_event is True
        and r.is_new_lead is False
        and r.actual_lead_id == initial_lead_by_canonical.get(r.canonical_lead_id)
    )

    expected_lead_count = len(non_duplicate_cases)
    expected_webhook_count = len(non_duplicate_cases) + len(identity_dup_cases)

    dedup_correctness = (
        round(correct_identity_resolutions / len(identity_dup_cases), 4)
        if identity_dup_cases
        else 1.0
    )
    idempotency_correctness = (
        round(correct_replays / len(replay_cases), 4) if replay_cases else 1.0
    )

    return {
        "deduplication_cases_total": len(identity_dup_cases),
        "deduplication_correct_count": correct_identity_resolutions,
        "deduplication_correctness": dedup_correctness,
        "idempotency_cases_total": len(replay_cases),
        "idempotency_correct_count": correct_replays,
        "idempotency_correctness": idempotency_correctness,
        "expected_lead_record_count": expected_lead_count,
        "actual_lead_record_count": db_audit.actual_lead_count,
        "expected_webhook_event_count": expected_webhook_count,
        "actual_webhook_event_count": db_audit.actual_webhook_event_count,
        "duplicate_events_suppressed": correct_replays,
        "incorrect_merges": incorrect_merges,
        "actual_qualification_count": db_audit.actual_qualification_count,
        "actual_score_count": db_audit.actual_score_count,
        "actual_outbound_message_count": db_audit.actual_outbound_message_count,
        "actual_handoff_count": db_audit.actual_handoff_count,
        "actual_activity_count": db_audit.actual_activity_count,
    }
