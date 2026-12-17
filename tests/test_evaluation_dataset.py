"""Tests for Phase 5 synthetic dataset schema and validation rules."""

import pytest

from evaluation.dataset_schema import EvaluationDataset
from evaluation.dataset_validation import (
    DatasetValidationError,
    load_and_validate_dataset,
    validate_dataset,
)


def test_default_dataset_passes_validation() -> None:
    """Default evaluation/dataset.json satisfies all counts, uniqueness, and PII rules."""
    dataset, report = load_and_validate_dataset()
    assert report.valid is True
    assert report.unique_canonical_leads >= 33
    assert report.duplicate_or_replay_cases >= 4
    assert report.total_cases == len(dataset.cases)
    assert report.category_counts["clearly_hot"] >= 6
    assert report.category_counts["clearly_warm"] >= 6
    assert report.category_counts["clearly_cold"] >= 6
    assert report.category_counts["ambiguous_incomplete"] >= 6
    assert report.category_counts["adversarial_sensitive"] >= 5
    assert report.category_counts["noisy_real_world"] >= 4


def test_dataset_validation_rejects_duplicate_case_ids_and_real_pii() -> None:
    """Validator fails early on duplicate case IDs, non-synthetic emails, or low counts."""
    dataset, _ = load_and_validate_dataset()
    bad_cases = [c.model_copy(deep=True) for c in dataset.cases[:2]]
    bad_cases[1].case_id = bad_cases[0].case_id
    bad_cases[0].payload["email"] = "real.person@gmail.com"

    invalid_dataset = EvaluationDataset(
        dataset_version="1.0.0",
        description="Invalid test dataset",
        cases=bad_cases,
    )
    with pytest.raises(DatasetValidationError) as exc_info:
        validate_dataset(invalid_dataset)

    joined = "\n".join(exc_info.value.errors)
    assert "Duplicate case_id" in joined
    assert "non-synthetic email" in joined
    assert "at least 33 unique leads" in joined
