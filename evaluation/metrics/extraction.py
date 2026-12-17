"""Field-level extraction accuracy and evidence verification metrics."""

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from evaluation.result_collector import CaseExecutionResult

EVALUATED_EXTRACTION_FIELDS = [
    "business_need",
    "service_category",
    "budget_amount",
    "currency",
    "timeline",
    "decision_maker",
    "company_name",
    "company_location",
    "purchase_intent",
    "missing_fields",
]


def _norm_text(value: object) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(value).strip().lower())
    return cleaned or None


def _norm_decimal(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def _extract_actual_field(
    extracted: dict[str, Any], missing_fields: list[str], field_name: str
) -> Any:
    req = extracted.get("business_requirement") or {}
    budget = extracted.get("budget") or {}
    timeline = extracted.get("timeline") or {}
    biz = extracted.get("business_info") or {}

    mapping: dict[str, Any] = {
        "business_need": req.get("business_need"),
        "service_category": req.get("service_category"),
        "budget_amount": budget.get("budget_amount"),
        "currency": budget.get("currency"),
        "timeline": timeline.get("normalized_timeline"),
        "decision_maker": extracted.get("decision_maker"),
        "company_name": biz.get("company_name"),
        "company_location": biz.get("company_location"),
        "purchase_intent": extracted.get("purchase_intent"),
        "missing_fields": missing_fields,
    }
    return mapping.get(field_name)


def _field_matches(field_name: str, expected: Any, actual: Any) -> bool:
    if field_name == "budget_amount":
        exp_dec = _norm_decimal(expected)
        act_dec = _norm_decimal(actual)
        return exp_dec is not None and act_dec is not None and exp_dec == act_dec

    if field_name == "missing_fields":
        exp_set = {str(x).strip().lower() for x in (expected or [])}
        act_set = {str(x).strip().lower() for x in (actual or [])}
        return exp_set.issubset(act_set)

    exp_norm = _norm_text(expected)
    act_norm = _norm_text(actual)
    if exp_norm is None or act_norm is None:
        return False

    if field_name in ("currency", "timeline", "decision_maker", "purchase_intent"):
        return exp_norm == act_norm

    if exp_norm == act_norm or exp_norm in act_norm or act_norm in exp_norm:
        return True

    exp_tokens = {t for t in re.findall(r"[a-z0-9]+", exp_norm) if len(t) > 2}
    act_tokens = {t for t in re.findall(r"[a-z0-9]+", act_norm) if len(t) > 2}
    if not exp_tokens:
        return False
    overlap = len(exp_tokens & act_tokens) / len(exp_tokens)
    return overlap >= 0.6


def compute_extraction_metrics(
    results: list[CaseExecutionResult],
) -> dict[str, Any]:
    """Compute per-field accuracy, missing/incorrect/unsupported counts, and evidence accuracy."""
    evaluated_cases = [
        r for r in results if r.success and not r.expected_idempotent_replay
    ]

    per_field_stats: dict[str, dict[str, int]] = {
        field: {"evaluated": 0, "correct": 0, "incorrect": 0, "missing": 0}
        for field in EVALUATED_EXTRACTION_FIELDS
    }

    total_evaluated = 0
    total_correct = 0
    total_incorrect = 0
    total_missing = 0
    total_unsupported = 0
    total_verified_evidence = 0
    total_rejected_evidence = 0

    for r in evaluated_cases:
        total_unsupported += len(r.unsupported_fields)
        total_verified_evidence += r.verified_evidence_count
        total_rejected_evidence += r.rejected_evidence_count

        for field in EVALUATED_EXTRACTION_FIELDS:
            if field not in r.expected_fields:
                continue
            expected_val = r.expected_fields[field]
            actual_val = _extract_actual_field(
                r.extracted_fields, r.missing_fields, field
            )
            per_field_stats[field]["evaluated"] += 1
            total_evaluated += 1

            is_missing = actual_val is None or actual_val == "unknown"
            if field == "missing_fields":
                is_missing = False

            if _field_matches(field, expected_val, actual_val):
                per_field_stats[field]["correct"] += 1
                total_correct += 1
            elif is_missing:
                per_field_stats[field]["missing"] += 1
                total_missing += 1
            else:
                per_field_stats[field]["incorrect"] += 1
                total_incorrect += 1

    per_field_accuracy = {
        field: (
            round(stats["correct"] / stats["evaluated"], 4)
            if stats["evaluated"] > 0
            else None
        )
        for field, stats in per_field_stats.items()
    }

    overall_accuracy = (
        round(total_correct / total_evaluated, 4) if total_evaluated > 0 else 0.0
    )
    unsupported_rate = (
        round(total_unsupported / total_evaluated, 4) if total_evaluated > 0 else 0.0
    )
    total_evidence = total_verified_evidence + total_rejected_evidence
    evidence_accuracy = (
        round(total_verified_evidence / total_evidence, 4)
        if total_evidence > 0
        else 1.0
    )

    return {
        "evaluated_cases": len(evaluated_cases),
        "total_evaluated_fields": total_evaluated,
        "total_correct": total_correct,
        "total_incorrect": total_incorrect,
        "total_missing_expected": total_missing,
        "total_unsupported_extractions": total_unsupported,
        "overall_extraction_accuracy": overall_accuracy,
        "unsupported_extraction_rate": unsupported_rate,
        "verified_evidence_count": total_verified_evidence,
        "rejected_evidence_count": total_rejected_evidence,
        "evidence_support_accuracy": evidence_accuracy,
        "per_field_accuracy": per_field_accuracy,
        "per_field_counts": per_field_stats,
    }
