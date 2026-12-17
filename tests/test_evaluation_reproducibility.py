"""Reproducibility and isolation tests for the end-to-end Phase 5 evaluation runner."""

from pathlib import Path

import pytest

from app.core.config import Settings
from app.providers.base import ProviderConfigError
from evaluation.compare_results import compare_prompt_runs
from evaluation.execution import build_evaluation_provider
from evaluation.metrics import compute_all_metrics_and_artifacts
from evaluation.runner import run_prompt_evaluation


def test_mock_evaluation_is_deterministic_and_isolated_from_dev_db(
    tmp_path: Path,
) -> None:
    """Running mock evaluation twice yields identical metrics without modifying dev DB."""
    dev_db = Path("data/leadflow.db")
    dev_mtime_before = dev_db.stat().st_mtime_ns if dev_db.exists() else None

    reports_a = tmp_path / "run_a"
    reports_b = tmp_path / "run_b"

    out_v1_a = run_prompt_evaluation(
        mode="mock", prompt_version="v1", reports_root=reports_a
    )
    metrics_v1_a = compute_all_metrics_and_artifacts(
        out_v1_a, prompt_version="v1", reports_root=reports_a
    )

    out_v1_b = run_prompt_evaluation(
        mode="mock", prompt_version="v1", reports_root=reports_b
    )
    metrics_v1_b = compute_all_metrics_and_artifacts(
        out_v1_b, prompt_version="v1", reports_root=reports_b
    )

    assert metrics_v1_a["classification"] == metrics_v1_b["classification"]
    assert metrics_v1_a["extraction"] == metrics_v1_b["extraction"]
    assert metrics_v1_a["routing"] == metrics_v1_b["routing"]
    assert metrics_v1_a["reliability"] == metrics_v1_b["reliability"]
    assert out_v1_a.manifest["evaluation_mode"] == "mock"

    out_v2_a = run_prompt_evaluation(
        mode="mock", prompt_version="v2", reports_root=reports_a
    )
    compute_all_metrics_and_artifacts(
        out_v2_a, prompt_version="v2", reports_root=reports_a
    )
    comparison = compare_prompt_runs(reports_root=reports_a)

    assert (reports_a / "comparison" / "evaluation_report.md").exists()
    assert (reports_a / "comparison" / "failure_analysis.md").exists()
    assert (reports_a / "comparison" / "comparison.md").exists()
    assert (reports_a / "v1" / "confusion_matrix.png").exists()
    assert (reports_a / "v2" / "confusion_matrix.png").exists()
    assert comparison["recommended_prompt"] in ("v1", "v2")

    if dev_mtime_before is not None:
        assert dev_db.stat().st_mtime_ns == dev_mtime_before


def test_live_mode_requires_configured_api_key() -> None:
    """Live evaluation mode fails fast when LLM_API_KEY is missing."""
    settings = Settings(_env_file=None, LLM_API_KEY=None)
    with pytest.raises(ProviderConfigError):
        build_evaluation_provider(mode="live", prompt_version="v1", settings=settings)
