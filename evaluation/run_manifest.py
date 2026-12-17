"""Reproducible run manifest schema for Phase 5 evaluation runs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class RunManifest(BaseModel):
    """Metadata describing a single evaluation run for full reproducibility."""

    run_id: str
    dataset_version: str
    dataset_hash: str
    prompt_version: str
    model_name: str
    rubric_version: str
    evaluation_mode: Literal["mock", "live"]
    started_at: datetime
    completed_at: datetime
    total_cases: int
    successful_cases: int
    failed_cases: int
    isolated_db_path: str
