"""Aggregated evaluation metrics calculation and artifact generation."""

import json
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from evaluation.metrics.classification import (
    compute_classification_metrics,
    write_confusion_matrix_artifacts,
)
from evaluation.metrics.extraction import compute_extraction_metrics
from evaluation.metrics.performance import compute_performance_and_cost_metrics
from evaluation.metrics.reliability import compute_reliability_metrics
from evaluation.metrics.routing import compute_routing_metrics
from evaluation.result_collector import EvaluationRunOutput
from evaluation.runner import REPORTS_ROOT


def compute_all_metrics_and_artifacts(
    output: EvaluationRunOutput,
    *,
    prompt_version: str,
    reports_root: Path = REPORTS_ROOT,
) -> dict[str, Any]:
    """Compute all metrics and persist metrics.json, failures.json, and confusion matrix."""
    from evaluation.failure_analysis import analyze_failures

    settings = get_settings()
    version_dir = reports_root / prompt_version
    version_dir.mkdir(parents=True, exist_ok=True)

    cls_metrics = compute_classification_metrics(output.results)
    ext_metrics = compute_extraction_metrics(output.results)
    rte_metrics = compute_routing_metrics(output.results)
    rel_metrics = compute_reliability_metrics(output.results, output.database_audit)
    perf_metrics = compute_performance_and_cost_metrics(
        output.results,
        input_cost_per_1m=settings.LLM_INPUT_COST_PER_1M_TOKENS,
        output_cost_per_1m=settings.LLM_OUTPUT_COST_PER_1M_TOKENS,
    )
    failures = analyze_failures(output.results)

    write_confusion_matrix_artifacts(
        cls_metrics["confusion_matrix"],
        csv_path=version_dir / "confusion_matrix.csv",
        png_path=version_dir / "confusion_matrix.png",
        title=(
            f"LeadFlow AI Event Confusion Matrix ({prompt_version.upper()}, "
            f"mode={output.manifest['evaluation_mode']})"
        ),
    )
    canonical_cls = cls_metrics.get("canonical_lead_level", {})
    if canonical_cls:
        write_confusion_matrix_artifacts(
            canonical_cls["confusion_matrix"],
            csv_path=version_dir / "confusion_matrix_canonical.csv",
            png_path=version_dir / "confusion_matrix_canonical.png",
            title=(
                f"LeadFlow AI Canonical-Lead Confusion Matrix ({prompt_version.upper()}, "
                f"mode={output.manifest['evaluation_mode']})"
            ),
        )

    combined = {
        "manifest": output.manifest,
        "classification": cls_metrics,
        "extraction": ext_metrics,
        "routing": rte_metrics,
        "reliability": rel_metrics,
        "performance_and_cost": perf_metrics,
        "failure_count": len(failures),
    }

    (version_dir / "metrics.json").write_text(
        json.dumps(combined, indent=2), encoding="utf-8"
    )
    (version_dir / "failures.json").write_text(
        json.dumps(failures, indent=2), encoding="utf-8"
    )
    return combined
