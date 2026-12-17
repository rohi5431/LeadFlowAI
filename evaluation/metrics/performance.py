"""Latency percentiles and configurable LLM token cost estimation metrics."""

import statistics
from typing import Any

from evaluation.result_collector import CaseExecutionResult


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    low = int(rank)
    high = min(low + 1, len(sorted_values) - 1)
    fraction = rank - low
    return sorted_values[low] + fraction * (sorted_values[high] - sorted_values[low])


def compute_performance_and_cost_metrics(
    results: list[CaseExecutionResult],
    *,
    input_cost_per_1m: float | None = None,
    output_cost_per_1m: float | None = None,
) -> dict[str, Any]:
    """Compute latency statistics and optional token-based estimated LLM cost."""
    total_latencies = sorted(r.total_latency_ms for r in results)
    qual_latencies = [
        r.qualification_latency_ms
        for r in results
        if r.success and not r.expected_idempotent_replay
    ]
    sr_latencies = [
        r.scoring_routing_latency_ms
        for r in results
        if r.success and not r.expected_idempotent_replay
    ]
    failed_count = sum(1 for r in results if not r.success)
    successful_leads = sum(
        1 for r in results if r.success and not r.expected_idempotent_replay
    )

    input_token_values = [r.input_tokens for r in results if r.input_tokens is not None]
    output_token_values = [r.output_tokens for r in results if r.output_tokens is not None]

    total_input_tokens: int | None = (
        sum(input_token_values) if input_token_values else None
    )
    total_output_tokens: int | None = (
        sum(output_token_values) if output_token_values else None
    )

    estimated_total_cost: float | None = None
    avg_cost_per_lead: float | None = None
    cost_status = "unavailable"

    if (
        total_input_tokens is not None
        and total_output_tokens is not None
        and input_cost_per_1m is not None
        and output_cost_per_1m is not None
    ):
        estimated_total_cost = round(
            (total_input_tokens / 1_000_000.0) * input_cost_per_1m
            + (total_output_tokens / 1_000_000.0) * output_cost_per_1m,
            6,
        )
        avg_cost_per_lead = (
            round(estimated_total_cost / successful_leads, 6)
            if successful_leads > 0
            else 0.0
        )
        cost_status = "estimated"
    elif total_input_tokens is None and total_output_tokens is None:
        cost_status = "unavailable_no_token_usage"
    else:
        cost_status = "unavailable_no_pricing_configured"

    return {
        "total_cases": len(results),
        "failed_request_count": failed_count,
        "mean_latency_ms": (
            round(statistics.mean(total_latencies), 2) if total_latencies else 0.0
        ),
        "median_latency_ms": (
            round(statistics.median(total_latencies), 2) if total_latencies else 0.0
        ),
        "p95_latency_ms": round(_percentile(total_latencies, 95.0), 2),
        "min_latency_ms": round(min(total_latencies), 2) if total_latencies else 0.0,
        "max_latency_ms": round(max(total_latencies), 2) if total_latencies else 0.0,
        "qualification_mean_latency_ms": (
            round(statistics.mean(qual_latencies), 2) if qual_latencies else 0.0
        ),
        "scoring_routing_mean_latency_ms": (
            round(statistics.mean(sr_latencies), 2) if sr_latencies else 0.0
        ),
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "cost_status": cost_status,
        "is_cost_estimate": True,
        "estimated_total_cost_usd": estimated_total_cost,
        "average_estimated_cost_per_lead_usd": avg_cost_per_lead,
    }
