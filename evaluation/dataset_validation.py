"""Dataset loader, integrity checks, and CLI validator for Phase 5."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from evaluation.dataset_schema import DatasetCategory, EvaluationDataset

DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"

REQUIRED_CATEGORY_MINIMUMS: dict[DatasetCategory, int] = {
    DatasetCategory.CLEARLY_HOT: 6,
    DatasetCategory.CLEARLY_WARM: 6,
    DatasetCategory.CLEARLY_COLD: 6,
    DatasetCategory.AMBIGUOUS_INCOMPLETE: 6,
    DatasetCategory.ADVERSARIAL_SENSITIVE: 5,
    DatasetCategory.NOISY_REAL_WORLD: 4,
    DatasetCategory.DUPLICATE_OR_REPLAY: 4,
}

MINIMUM_UNIQUE_LEADS = 33

_SYNTHETIC_EMAIL_DOMAIN_SUFFIXES = ("@example.com", "@synth-leadflow.test", "@example.org")
_SYNTHETIC_PHONE_RE = re.compile(r"^\+?91[\s-]?90000[\s-]?000\d{2}$|^\+?1[\s-]?555[\s-]?01\d{2}$")


class DatasetValidationError(ValueError):
    """Raised when the synthetic evaluation dataset fails structural or safety validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("Dataset validation failed:\n- " + "\n- ".join(errors))


class DatasetValidationReport(BaseModel):
    """Summary produced after validating an evaluation dataset."""

    valid: bool
    dataset_version: str
    dataset_hash: str
    total_cases: int
    unique_canonical_leads: int
    duplicate_or_replay_cases: int
    category_counts: dict[str, int]
    errors: list[str]


def compute_dataset_hash(dataset_path: Path = DEFAULT_DATASET_PATH) -> str:
    """Compute deterministic SHA-256 hash of the dataset JSON file."""
    return hashlib.sha256(dataset_path.read_bytes()).hexdigest()


def load_dataset(dataset_path: Path = DEFAULT_DATASET_PATH) -> EvaluationDataset:
    """Load and parse evaluation dataset JSON into EvaluationDataset."""
    raw_data = json.loads(dataset_path.read_text(encoding="utf-8"))
    return EvaluationDataset.model_validate(raw_data)


def validate_dataset(
    dataset: EvaluationDataset, *, dataset_hash: str = ""
) -> DatasetValidationReport:
    """Validate dataset counts, unique IDs, synthetic PII safety, and identity consistency."""
    errors: list[str] = []

    case_ids = [c.case_id for c in dataset.cases]
    duplicate_case_ids = [cid for cid, cnt in Counter(case_ids).items() if cnt > 1]
    if duplicate_case_ids:
        errors.append(f"Duplicate case_id values found: {duplicate_case_ids}")

    category_counts = Counter(c.category.value for c in dataset.cases)
    for cat, minimum in REQUIRED_CATEGORY_MINIMUMS.items():
        actual = category_counts.get(cat.value, 0)
        if actual < minimum:
            errors.append(
                f"Category '{cat.value}' requires at least {minimum} cases (found {actual})."
            )

    non_duplicate_leads = {
        c.canonical_lead_id for c in dataset.cases if not c.expected_duplicate
    }
    if len(non_duplicate_leads) < MINIMUM_UNIQUE_LEADS:
        errors.append(
            f"Dataset requires at least {MINIMUM_UNIQUE_LEADS} unique leads "
            f"(found {len(non_duplicate_leads)})."
        )

    seen_leads: set[str] = set()
    seen_events: set[tuple[str, str]] = set()
    duplicate_count = 0

    for case in dataset.cases:
        payload: dict[str, Any] = case.payload
        if payload.get("event_id") != case.event_id:
            errors.append(
                f"{case.case_id}: payload.event_id '{payload.get('event_id')}' "
                f"does not match case.event_id '{case.event_id}'."
            )
        if not str(payload.get("message", "")).strip():
            errors.append(f"{case.case_id}: payload.message must be non-empty.")

        # Ensure synthetic-only email and phone values.
        raw_email = payload.get("email")
        if isinstance(raw_email, str) and raw_email.strip():
            lowered_email = raw_email.strip().lower()
            if not any(lowered_email.endswith(sfx) for sfx in _SYNTHETIC_EMAIL_DOMAIN_SUFFIXES):
                errors.append(
                    f"{case.case_id}: non-synthetic email domain used in '{raw_email}'."
                )

        raw_phone = payload.get("phone")
        if isinstance(raw_phone, str) and raw_phone.strip():
            if not _SYNTHETIC_PHONE_RE.match(raw_phone.strip()):
                errors.append(
                    f"{case.case_id}: phone '{raw_phone}' does not match synthetic test ranges."
                )

        event_key = (case.source, case.event_id)
        if case.expected_duplicate:
            duplicate_count += 1
            if case.canonical_lead_id not in seen_leads:
                errors.append(
                    f"{case.case_id}: duplicate case references unknown earlier "
                    f"canonical_lead_id '{case.canonical_lead_id}'."
                )
            if case.expected_idempotent_replay:
                if event_key not in seen_events:
                    errors.append(
                        f"{case.case_id}: expected_idempotent_replay=True requires an "
                        f"earlier case with event key {event_key}."
                    )
            elif event_key in seen_events:
                errors.append(
                    f"{case.case_id}: non-replay duplicate reuses event key {event_key}."
                )
        else:
            if case.canonical_lead_id in seen_leads:
                errors.append(
                    f"{case.case_id}: non-duplicate case reuses canonical_lead_id "
                    f"'{case.canonical_lead_id}'."
                )
            if event_key in seen_events:
                errors.append(
                    f"{case.case_id}: non-replay case reuses event key {event_key}."
                )
            seen_leads.add(case.canonical_lead_id)

        seen_events.add(event_key)

    if duplicate_count < 4:
        errors.append(
            f"Dataset requires at least 4 duplicate/replay cases (found {duplicate_count})."
        )

    report = DatasetValidationReport(
        valid=len(errors) == 0,
        dataset_version=dataset.dataset_version,
        dataset_hash=dataset_hash,
        total_cases=len(dataset.cases),
        unique_canonical_leads=len(non_duplicate_leads),
        duplicate_or_replay_cases=duplicate_count,
        category_counts=dict(sorted(category_counts.items())),
        errors=errors,
    )
    if not report.valid:
        raise DatasetValidationError(errors)
    return report


def load_and_validate_dataset(
    dataset_path: Path = DEFAULT_DATASET_PATH,
) -> tuple[EvaluationDataset, DatasetValidationReport]:
    """Load and validate dataset, returning both dataset and validation report."""
    dataset = load_dataset(dataset_path)
    dataset_hash = compute_dataset_hash(dataset_path)
    report = validate_dataset(dataset, dataset_hash=dataset_hash)
    return dataset, report


def main() -> None:
    """CLI entrypoint: python -m evaluation.dataset_validation."""
    _, report = load_and_validate_dataset()
    print(json.dumps(report.model_dump(mode="json"), indent=2))


if __name__ == "__main__":
    main()
