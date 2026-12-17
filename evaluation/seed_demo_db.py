"""Idempotent CLI helper to populate the local dev database (data/leadflow.db) for UI demos."""

import json

from app.core.config import get_settings
from app.database.session import SessionLocal, engine, init_db
from evaluation.dataset_validation import DEFAULT_DATASET_PATH, load_and_validate_dataset
from evaluation.execution import MockEvaluationProvider
from evaluation.runner import _execute_single_case


def seed_development_database() -> dict[str, int]:
    """Replay the 38 synthetic demo cases into DATABASE_URL idempotently via real services."""
    get_settings.cache_clear()
    settings = get_settings()
    init_db(engine)

    dataset, _ = load_and_validate_dataset(DEFAULT_DATASET_PATH)
    provider = MockEvaluationProvider(
        prompt_version="v2",
        model_name="demo-seed-v2",
    )

    canonical_map: dict[str, list[int]] = {}
    processed = 0
    replays = 0

    with SessionLocal() as db:
        for case in dataset.cases:
            res = _execute_single_case(
                db,
                case=case,
                provider=provider,
                prompt_version="v2",
                evaluation_mode="mock",
                settings=settings,
                canonical_lead_map=canonical_map,
            )
            if res.is_duplicate_event:
                replays += 1
            elif res.success:
                processed += 1

    return {
        "total_cases": len(dataset.cases),
        "processed_new_events": processed,
        "idempotent_replays": replays,
        "unique_canonical_leads": len(canonical_map),
    }


def main() -> None:
    """CLI entrypoint: python -m evaluation.seed_demo_db."""
    summary = seed_development_database()
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
