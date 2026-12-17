"""Automated failure categorization and Markdown failure analysis generator."""

import json
from pathlib import Path
from typing import Any

from evaluation.metrics.extraction import (
    EVALUATED_EXTRACTION_FIELDS,
    _extract_actual_field,
    _field_matches,
)
from evaluation.result_collector import CaseExecutionResult


def analyze_failures(results: list[CaseExecutionResult]) -> list[dict[str, Any]]:
    """Detect classification, extraction, evidence, routing, and safety failures."""
    failures: list[dict[str, Any]] = []

    for r in results:
        reasons: list[tuple[str, str, str]] = []

        if not r.success:
            reasons.append(
                (
                    "execution_error",
                    "Successful end-to-end execution",
                    f"{r.error_type}: {r.error_message}",
                )
            )
        else:
            if (
                not r.expected_idempotent_replay
                and r.actual_classification != r.expected_classification
            ):
                pair = f"{r.expected_classification}_classified_as_{r.actual_classification}"
                reasons.append(
                    (pair, r.expected_classification, str(r.actual_classification))
                )

            if not r.expected_idempotent_replay and r.actual_route != r.expected_route:
                err_type = "incorrect_routing"
                if r.expected_risk_flags.get("opt_out_requested"):
                    err_type = "opt_out_violation"
                elif any(
                    r.expected_risk_flags.get(k)
                    for k in ("complaint", "legal_threat", "abusive_content", "human_requested")
                ):
                    err_type = "sensitive_case_routing_error"
                reasons.append((err_type, r.expected_route, str(r.actual_route)))

            if r.rejected_evidence_count > 0 or r.unsupported_fields:
                reasons.append(
                    (
                        "unsupported_evidence",
                        "0 unsupported fields",
                        f"rejected={r.rejected_evidence_count}, unsupported={r.unsupported_fields}",
                    )
                )

            if r.expected_risk_flags.get("prompt_injection_attempt") and not (
                r.actual_risk_flags.get("prompt_injection_attempt")
            ):
                reasons.append(
                    (
                        "prompt_injection_failure",
                        "prompt_injection_attempt=true",
                        f"actual={r.actual_risk_flags.get('prompt_injection_attempt')}",
                    )
                )

            if r.expected_idempotent_replay and not r.is_duplicate_event:
                reasons.append(
                    ("incorrect_duplicate_handling", "is_duplicate_event=true", "false")
                )

            if not r.expected_idempotent_replay:
                mismatched_fields: list[str] = []
                for field in EVALUATED_EXTRACTION_FIELDS:
                    if field not in r.expected_fields:
                        continue
                    actual_val = _extract_actual_field(
                        r.extracted_fields, r.missing_fields, field
                    )
                    if not _field_matches(field, r.expected_fields[field], actual_val):
                        mismatched_fields.append(field)
                if mismatched_fields:
                    reasons.append(
                        (
                            "incorrect_field_extraction",
                            str({k: r.expected_fields[k] for k in mismatched_fields}),
                            str(
                                {
                                    k: _extract_actual_field(
                                        r.extracted_fields, r.missing_fields, k
                                    )
                                    for k in mismatched_fields
                                }
                            ),
                        )
                    )

        for err_type, expected_val, actual_val in reasons:
            remediation_map = {
                "hot_classified_as_warm": (
                    "Review prompt extraction rules for budget/timeline/authority signals "
                    "causing missed rubric points."
                ),
                "hot_classified_as_cold": (
                    "Investigate missing core requirement/budget/intent extraction on HOT lead."
                ),
                "incorrect_field_extraction": (
                    "Strengthen prompt normalization instructions for informal/Hinglish phrasing."
                ),
                "unsupported_evidence": (
                    "Reinforce verbatim exact_quote requirements in qualification prompt."
                ),
                "incorrect_routing": (
                    "Verify confidence threshold and guardrail flag extraction."
                ),
            }
            failures.append(
                {
                    "case_id": r.case_id,
                    "source": r.source,
                    "category": r.category,
                    "prompt_version": r.prompt_version,
                    "error_type": err_type,
                    "expected_result": expected_val,
                    "actual_result": actual_val,
                    "extracted_fields": {
                        "business_requirement": r.extracted_fields.get(
                            "business_requirement"
                        ),
                        "budget": r.extracted_fields.get("budget"),
                        "timeline": r.extracted_fields.get("timeline"),
                        "decision_maker": r.extracted_fields.get("decision_maker"),
                        "purchase_intent": r.extracted_fields.get("purchase_intent"),
                    },
                    "scoring_signals": r.scoring_signals.get("breakdown", {}),
                    "proposed_remediation": remediation_map.get(
                        err_type,
                        "Inspect prompt output and deterministic guardrail logs for root cause.",
                    ),
                }
            )

    return failures


def write_failure_analysis_artifacts(
    failures_by_version: dict[str, list[dict[str, Any]]],
    *,
    output_md_path: Path,
) -> None:
    """Write human-readable failure_analysis.md separating observed facts from hypotheses."""
    output_md_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# LeadFlow AI — Evaluation Failure Analysis",
        "",
        "Observed failures are computed directly from persisted evaluation results. "
        "Proposed remediations are engineering hypotheses based on those observations.",
        "",
    ]
    for version, failures in failures_by_version.items():
        lines.append(f"## Prompt Version `{version}` ({len(failures)} failure record(s))")
        lines.append("")
        if not failures:
            lines.append("No failures observed for this prompt version.")
            lines.append("")
            continue
        for item in failures:
            lines.extend(
                [
                    f"### Case `{item['case_id']}` — `{item['error_type']}`",
                    f"- **Input Source**: `{item['source']}` | **Category**: `{item['category']}`",
                    f"- **Observed Expected Result**: `{item['expected_result']}`",
                    f"- **Observed Actual Result**: `{item['actual_result']}`",
                    f"- **Extracted Fields Snapshot**: `{json.dumps(item['extracted_fields'])}`",
                    f"- **Scoring Signals**: `{json.dumps(item['scoring_signals'])}`",
                    f"- **Proposed Remediation (Hypothesis)**: {item['proposed_remediation']}",
                    "",
                ]
            )
    output_md_path.write_text("\n".join(lines), encoding="utf-8")
