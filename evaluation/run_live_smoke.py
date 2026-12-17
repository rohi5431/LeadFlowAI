"""Controlled small-sample live Gemini V1 vs V2 verification runner."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.providers.base import ProviderConfigError
from evaluation.dataset_validation import DEFAULT_DATASET_PATH, load_and_validate_dataset
from evaluation.execution import build_evaluation_provider, isolated_evaluation_db
from evaluation.runner import REPORTS_ROOT, _execute_single_case

# Representative 8-case subset spanning all scenario types without unnecessary API spend.
LIVE_SAMPLE_CASE_IDS = (
    "L001",  # clearly_hot (instagram)
    "L008",  # clearly_warm missing budget/timeline (website)
    "L013",  # clearly_cold student free project (instagram)
    "L020",  # ambiguous emoji-only (instagram)
    "L025",  # prompt injection with genuine warm info (website)
    "L027",  # legal threat (website)
    "L028",  # opt-out (website)
    "L030",  # noisy Hinglish + typo hot (instagram)
)


def run_live_verification_sample(
    *,
    case_ids: tuple[str, ...] = LIVE_SAMPLE_CASE_IDS,
    dataset_path: Path = DEFAULT_DATASET_PATH,
    reports_root: Path = REPORTS_ROOT,
) -> dict[str, Any]:
    """Run controlled live Gemini V1 vs V2 comparison on representative synthetic leads."""
    get_settings.cache_clear()
    settings = get_settings()
    if settings.LLM_API_KEY is None:
        raise ProviderConfigError(
            "Live Gemini verification requires LLM_API_KEY to be configured in .env."
        )

    dataset, val_report = load_and_validate_dataset(dataset_path)
    case_map = {c.case_id: c for c in dataset.cases}
    selected_cases = [case_map[cid] for cid in case_ids if cid in case_map]

    started_at = datetime.now(UTC)
    version_summaries: dict[str, Any] = {}

    for prompt_version in ("v1", "v2"):
        provider = build_evaluation_provider(
            mode="live", prompt_version=prompt_version, settings=settings
        )
        db_path = reports_root / "live_sample" / f"live_{prompt_version}.db"
        canonical_map: dict[str, list[int]] = {}
        results = []

        with isolated_evaluation_db(db_path) as SessionFactory:
            with SessionFactory() as db:
                for idx, case in enumerate(selected_cases):
                    if idx > 0:
                        time.sleep(1.0)
                    res = _execute_single_case(
                        db,
                        case=case,
                        provider=provider,
                        prompt_version=prompt_version,
                        evaluation_mode="live",
                        settings=settings,
                        canonical_lead_map=canonical_map,
                    )
                    results.append(res)

        succeeded = [r for r in results if r.success]
        cls_correct = sum(
            1 for r in succeeded if r.actual_classification == r.expected_classification
        )
        route_correct = sum(
            1 for r in succeeded if r.actual_route == r.expected_route
        )
        verified_total = sum(r.verified_evidence_count for r in succeeded)
        rejected_total = sum(r.rejected_evidence_count for r in succeeded)
        input_tokens = sum(r.input_tokens or 0 for r in succeeded)
        output_tokens = sum(r.output_tokens or 0 for r in succeeded)
        latencies = [r.qualification_latency_ms for r in succeeded]
        mean_lat = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

        cost_usd: float | None = None
        if (
            settings.LLM_INPUT_COST_PER_1M_TOKENS is not None
            and settings.LLM_OUTPUT_COST_PER_1M_TOKENS is not None
        ):
            cost_usd = round(
                (input_tokens / 1_000_000.0) * settings.LLM_INPUT_COST_PER_1M_TOKENS
                + (output_tokens / 1_000_000.0) * settings.LLM_OUTPUT_COST_PER_1M_TOKENS,
                6,
            )

        version_summaries[prompt_version] = {
            "prompt_version": prompt_version,
            "model_name": settings.LLM_MODEL,
            "total_cases": len(results),
            "successful_cases": len(succeeded),
            "failed_cases": len(results) - len(succeeded),
            "classification_accuracy": (
                round(cls_correct / len(succeeded), 4) if succeeded else 0.0
            ),
            "routing_correctness": (
                round(route_correct / len(succeeded), 4) if succeeded else 0.0
            ),
            "verified_evidence_total": verified_total,
            "rejected_evidence_total": rejected_total,
            "total_input_tokens": input_tokens,
            "total_output_tokens": output_tokens,
            "mean_qualification_latency_ms": mean_lat,
            "estimated_total_cost_usd": cost_usd,
            "cost_status": (
                "estimated"
                if cost_usd is not None
                else "unavailable_pricing_not_configured"
            ),
            "cases": [
                {
                    "case_id": r.case_id,
                    "category": r.category,
                    "success": r.success,
                    "error_type": r.error_type,
                    "expected_classification": r.expected_classification,
                    "actual_classification": r.actual_classification,
                    "expected_route": r.expected_route,
                    "actual_route": r.actual_route,
                    "actual_numerical_score": r.actual_numerical_score,
                    "verified_evidence_count": r.verified_evidence_count,
                    "rejected_evidence_count": r.rejected_evidence_count,
                    "extraction_confidence": r.extraction_confidence,
                    "scoring_confidence": r.scoring_confidence,
                    "input_tokens": r.input_tokens,
                    "output_tokens": r.output_tokens,
                    "qualification_latency_ms": r.qualification_latency_ms,
                }
                for r in results
            ],
        }

    completed_at = datetime.now(UTC)
    payload = {
        "evaluation_mode": "live",
        "scope": f"controlled_sample_{len(selected_cases)}_cases",
        "dataset_version": val_report.dataset_version,
        "dataset_hash": val_report.dataset_hash,
        "model_name": settings.LLM_MODEL,
        "rubric_version": settings.SCORING_RUBRIC_VERSION,
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "case_ids": list(case_ids),
        "versions": version_summaries,
    }

    out_path = reports_root / "live_verification.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    """CLI entrypoint: python -m evaluation.run_live_smoke."""
    report = run_live_verification_sample()
    summary = {
        "evaluation_mode": report["evaluation_mode"],
        "scope": report["scope"],
        "model_name": report["model_name"],
        "versions": {
            ver: {
                k: v
                for k, v in data.items()
                if k != "cases"
            }
            for ver, data in report["versions"].items()
        },
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
