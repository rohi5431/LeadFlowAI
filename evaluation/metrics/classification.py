"""Classification metrics and Matplotlib/CSV confusion matrix generation."""

import csv
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

from evaluation.result_collector import CaseExecutionResult

CLASS_LABELS = ["hot", "warm", "cold"]
DISPLAY_LABELS = ["Hot", "Warm", "Cold"]


def _compute_metrics_subset(evaluated: list[CaseExecutionResult]) -> dict[str, Any]:
    """Compute accuracy, precision/recall/F1, and confusion matrix for a subset."""
    if not evaluated:
        empty_matrix = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
        return {
            "evaluated_count": 0,
            "overall_accuracy": 0.0,
            "hot_precision": 0.0,
            "hot_recall": 0.0,
            "hot_f1": 0.0,
            "warm_precision": 0.0,
            "warm_recall": 0.0,
            "warm_f1": 0.0,
            "cold_precision": 0.0,
            "cold_recall": 0.0,
            "cold_f1": 0.0,
            "macro_f1": 0.0,
            "weighted_f1": 0.0,
            "hot_classified_as_warm": [],
            "hot_classified_as_cold": [],
            "confusion_matrix": empty_matrix,
            "labels": CLASS_LABELS,
            "sklearn_report": {},
        }

    y_true = [r.expected_classification for r in evaluated]
    y_pred = [str(r.actual_classification) for r in evaluated]

    report = classification_report(
        y_true,
        y_pred,
        labels=CLASS_LABELS,
        output_dict=True,
        zero_division=0,
    )
    overall_acc = float(accuracy_score(y_true, y_pred))
    cm = confusion_matrix(y_true, y_pred, labels=CLASS_LABELS).tolist()

    hot_as_warm = [
        r.case_id
        for r in evaluated
        if r.expected_classification == "hot" and r.actual_classification == "warm"
    ]
    hot_as_cold = [
        r.case_id
        for r in evaluated
        if r.expected_classification == "hot" and r.actual_classification == "cold"
    ]

    return {
        "evaluated_count": len(evaluated),
        "overall_accuracy": round(overall_acc, 4),
        "hot_precision": round(float(report["hot"]["precision"]), 4),
        "hot_recall": round(float(report["hot"]["recall"]), 4),
        "hot_f1": round(float(report["hot"]["f1-score"]), 4),
        "warm_precision": round(float(report["warm"]["precision"]), 4),
        "warm_recall": round(float(report["warm"]["recall"]), 4),
        "warm_f1": round(float(report["warm"]["f1-score"]), 4),
        "cold_precision": round(float(report["cold"]["precision"]), 4),
        "cold_recall": round(float(report["cold"]["recall"]), 4),
        "cold_f1": round(float(report["cold"]["f1-score"]), 4),
        "macro_f1": round(float(report["macro avg"]["f1-score"]), 4),
        "weighted_f1": round(float(report["weighted avg"]["f1-score"]), 4),
        "hot_classified_as_warm": hot_as_warm,
        "hot_classified_as_cold": hot_as_cold,
        "confusion_matrix": cm,
        "labels": CLASS_LABELS,
        "sklearn_report": report,
    }


def compute_classification_metrics(
    results: list[CaseExecutionResult],
) -> dict[str, Any]:
    """Compute both event-level and canonical-lead-level classification metrics.

    - Event-level excludes exact idempotent webhook replays so repeated deliveries are
      not double-counted as classification decisions.
    - Canonical-lead-level deduplicates by `canonical_lead_id` (retaining each lead's
      latest processed event) so cross-channel duplicates are counted once per lead.
    """
    event_evaluated = [
        r
        for r in results
        if r.success and not r.expected_idempotent_replay and r.actual_classification
    ]
    replay_excluded_count = sum(1 for r in results if r.expected_idempotent_replay)

    by_canonical: dict[str, CaseExecutionResult] = {}
    for item in event_evaluated:
        # Keep non-duplicate canonical entry first if present, else latest processed outcome.
        if item.canonical_lead_id not in by_canonical or not item.expected_duplicate:
            by_canonical[item.canonical_lead_id] = item
    canonical_evaluated = list(by_canonical.values())

    event_metrics = _compute_metrics_subset(event_evaluated)
    canonical_metrics = _compute_metrics_subset(canonical_evaluated)

    return {
        **event_metrics,
        "event_level": event_metrics,
        "canonical_lead_level": canonical_metrics,
        "replay_events_excluded": replay_excluded_count,
        "denominator_notes": (
            f"Event-level evaluates {len(event_evaluated)} non-replay webhook events "
            f"(excluding {replay_excluded_count} idempotent replay(s)); canonical-lead-level "
            f"evaluates {len(canonical_evaluated)} unique canonical leads."
        ),
    }


def write_confusion_matrix_artifacts(
    matrix: list[list[int]],
    *,
    csv_path: Path,
    png_path: Path,
    title: str,
) -> None:
    """Persist confusion matrix as CSV and annotated Matplotlib PNG."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["actual_\\predicted", *DISPLAY_LABELS])
        for row_label, row_values in zip(DISPLAY_LABELS, matrix, strict=True):
            writer.writerow([row_label, *row_values])

    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    im = ax.imshow(matrix, interpolation="nearest", cmap="Blues")
    fig.colorbar(im, ax=ax)

    ax.set(
        xticks=[0, 1, 2],
        yticks=[0, 1, 2],
        xticklabels=DISPLAY_LABELS,
        yticklabels=DISPLAY_LABELS,
        ylabel="Actual Class",
        xlabel="Predicted Class",
        title=title,
    )

    max_val = max((max(row) for row in matrix), default=1) or 1
    threshold = max_val / 2.0
    for i in range(len(matrix)):
        for j in range(len(matrix[i])):
            value = matrix[i][j]
            color = "white" if value > threshold else "black"
            ax.text(j, i, str(value), ha="center", va="center", color=color, fontsize=12)

    fig.tight_layout()
    fig.savefig(png_path, dpi=150)
    plt.close(fig)
