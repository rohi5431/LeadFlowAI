"""Prompt V1 vs V2 comparison and comprehensive Markdown evaluation report generator."""

import json
from pathlib import Path
from typing import Any

from evaluation.dataset_validation import DEFAULT_DATASET_PATH, load_and_validate_dataset
from evaluation.failure_analysis import write_failure_analysis_artifacts
from evaluation.runner import REPORTS_ROOT


def _pct(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value * 100:.2f}%"


def _cost_str(perf: dict[str, Any]) -> str:
    val = perf.get("average_estimated_cost_per_lead_usd")
    if val is None:
        return f"Unavailable ({perf.get('cost_status', 'unavailable')})"
    return f"USD {val:.6f} (est.)"


def _matrix_md_table(matrix: list[list[int]]) -> list[str]:
    labels = ["Hot", "Warm", "Cold"]
    lines = [
        "| Actual \\ Predicted | Hot | Warm | Cold |",
        "| --- | ---: | ---: | ---: |",
    ]
    for label, row in zip(labels, matrix, strict=True):
        lines.append(f"| **{label}** | {row[0]} | {row[1]} | {row[2]} |")
    return lines


def _recommend_prompt(m1: dict[str, Any], m2: dict[str, Any]) -> tuple[str, str]:
    """Select recommended prompt prioritizing safety routing and Hot-lead recall."""
    v1_cls, v2_cls = m1["classification"], m2["classification"]
    v1_rte, v2_rte = m1["routing"], m2["routing"]
    v1_ext, v2_ext = m1["extraction"], m2["extraction"]

    v1_safe = (
        v1_rte["sensitive_case_escalation_correctness"],
        v1_rte["opt_out_enforcement_correctness"],
    )
    v2_safe = (
        v2_rte["sensitive_case_escalation_correctness"],
        v2_rte["opt_out_enforcement_correctness"],
    )

    if v2_safe < v1_safe:
        return (
            "v1",
            "Prompt V1 is recommended because Prompt V2 regressed on safety/opt-out routing.",
        )
    if v2_cls["hot_recall"] < v1_cls["hot_recall"] and v2_safe == v1_safe:
        return (
            "v1",
            "Prompt V1 is recommended because Prompt V2 reduced Hot-lead recall.",
        )

    score_v1 = (
        v1_cls["hot_recall"] * 0.35
        + v1_rte["routing_correctness"] * 0.25
        + v1_ext["overall_extraction_accuracy"] * 0.20
        + v1_cls["overall_accuracy"] * 0.20
    )
    score_v2 = (
        v2_cls["hot_recall"] * 0.35
        + v2_rte["routing_correctness"] * 0.25
        + v2_ext["overall_extraction_accuracy"] * 0.20
        + v2_cls["overall_accuracy"] * 0.20
    )
    winner = "v2" if score_v2 >= score_v1 else "v1"
    rationale = (
        f"Prompt {winner.upper()} is recommended based on Hot-lead recall "
        f"(V1={_pct(v1_cls['hot_recall'])} vs V2={_pct(v2_cls['hot_recall'])}), "
        f"routing correctness (V1={_pct(v1_rte['routing_correctness'])} vs "
        f"V2={_pct(v2_rte['routing_correctness'])}), extraction accuracy "
        f"(V1={_pct(v1_ext['overall_extraction_accuracy'])} vs "
        f"V2={_pct(v2_ext['overall_extraction_accuracy'])}), and preserved "
        "safety/opt-out enforcement."
    )
    return winner, rationale


def compare_prompt_runs(
    *,
    v1_version: str = "v1",
    v2_version: str = "v2",
    reports_root: Path = REPORTS_ROOT,
    dataset_path: Path = DEFAULT_DATASET_PATH,
) -> dict[str, Any]:
    """Compare V1 and V2 metrics and write comparison/evaluation/failure reports."""
    m1 = json.loads((reports_root / v1_version / "metrics.json").read_text(encoding="utf-8"))
    m2 = json.loads((reports_root / v2_version / "metrics.json").read_text(encoding="utf-8"))
    f1 = json.loads((reports_root / v1_version / "failures.json").read_text(encoding="utf-8"))
    f2 = json.loads((reports_root / v2_version / "failures.json").read_text(encoding="utf-8"))
    _, val_report = load_and_validate_dataset(dataset_path)

    comp_dir = reports_root / "comparison"
    comp_dir.mkdir(parents=True, exist_ok=True)

    recommended_prompt, recommendation_text = _recommend_prompt(m1, m2)

    c1, c2 = m1["classification"], m2["classification"]
    cc1 = c1.get("canonical_lead_level", c1)
    cc2 = c2.get("canonical_lead_level", c2)
    e1, e2 = m1["extraction"], m2["extraction"]
    r1, r2 = m1["routing"], m2["routing"]
    p1, p2 = m1["performance_and_cost"], m2["performance_and_cost"]
    rel1, rel2 = m1["reliability"], m2["reliability"]
    man1, man2 = m1["manifest"], m2["manifest"]

    rows = [
        (
            f"Event accuracy (n={c1['evaluated_count']})",
            _pct(c1["overall_accuracy"]),
            _pct(c2["overall_accuracy"]),
        ),
        (
            f"Canonical-lead accuracy (n={cc1['evaluated_count']})",
            _pct(cc1["overall_accuracy"]),
            _pct(cc2["overall_accuracy"]),
        ),
        ("Hot precision (event)", _pct(c1["hot_precision"]), _pct(c2["hot_precision"])),
        ("Hot recall (event)", _pct(c1["hot_recall"]), _pct(c2["hot_recall"])),
        ("Hot recall (canonical)", _pct(cc1["hot_recall"]), _pct(cc2["hot_recall"])),
        ("Warm recall (event)", _pct(c1["warm_recall"]), _pct(c2["warm_recall"])),
        ("Cold recall (event)", _pct(c1["cold_recall"]), _pct(c2["cold_recall"])),
        ("Macro F1 (event)", _pct(c1["macro_f1"]), _pct(c2["macro_f1"])),
        ("Macro F1 (canonical)", _pct(cc1["macro_f1"]), _pct(cc2["macro_f1"])),
        (
            "Extraction accuracy",
            _pct(e1["overall_extraction_accuracy"]),
            _pct(e2["overall_extraction_accuracy"]),
        ),
        ("Routing correctness", _pct(r1["routing_correctness"]), _pct(r2["routing_correctness"])),
        (
            "Evidence accuracy",
            _pct(e1["evidence_support_accuracy"]),
            _pct(e2["evidence_support_accuracy"]),
        ),
        ("Average latency (ms)", f"{p1['mean_latency_ms']:.2f}", f"{p2['mean_latency_ms']:.2f}"),
        ("Average cost per lead", _cost_str(p1), _cost_str(p2)),
    ]

    comparison_payload = {
        "evaluation_mode": man1["evaluation_mode"],
        "v1_run_id": man1["run_id"],
        "v2_run_id": man2["run_id"],
        "dataset_version": val_report.dataset_version,
        "dataset_hash": val_report.dataset_hash,
        "recommended_prompt": recommended_prompt,
        "recommendation_rationale": recommendation_text,
        "metrics_table": [
            {"metric": label, "prompt_v1": v1_val, "prompt_v2": v2_val}
            for label, v1_val, v2_val in rows
        ],
        "v1_metrics": m1,
        "v2_metrics": m2,
    }
    (comp_dir / "comparison.json").write_text(
        json.dumps(comparison_payload, indent=2), encoding="utf-8"
    )

    table_lines = [
        "| Metric | Prompt V1 | Prompt V2 |",
        "| --- | ---: | ---: |",
        *[f"| {label} | {v1_val} | {v2_val} |" for label, v1_val, v2_val in rows],
    ]
    mode_label = man1["evaluation_mode"].upper()
    mode_notice = (
        "> **Execution Mode Notice (`MOCK`)**: These metrics come from deterministic "
        "simulated pipeline execution (`MockEvaluationProvider`), not live Gemini API calls."
        if man1["evaluation_mode"] == "mock"
        else "> **Execution Mode Notice (`LIVE`)**: Measured against the live Gemini API."
    )

    comparison_md = "\n".join(
        [
            f"# LeadFlow AI — Prompt V1 vs V2 Comparison ({mode_label})",
            "",
            mode_notice,
            "",
            f"- **Dataset Version**: `{val_report.dataset_version}` "
            f"(`{val_report.dataset_hash[:12]}...`)",
            f"- **V1 Run ID**: `{man1['run_id']}` (model: `{man1['model_name']}`)",
            f"- **V2 Run ID**: `{man2['run_id']}` (model: `{man2['model_name']}`)",
            "",
            "## Comparison Table",
            "",
            *table_lines,
            "",
            "## Recommendation",
            "",
            recommendation_text,
            "",
        ]
    )
    (comp_dir / "comparison.md").write_text(comparison_md, encoding="utf-8")

    write_failure_analysis_artifacts(
        {v1_version: f1, v2_version: f2},
        output_md_path=comp_dir / "failure_analysis.md",
    )

    # Full 20-section evaluation_report.md
    report_lines = [
        f"# LeadFlow AI — End-to-End Evaluation Report ({mode_label})",
        "",
        mode_notice,
        "",
        "## 1. Executive Summary",
        "",
        f"Evaluated `{val_report.total_cases}` synthetic webhook events "
        f"(`{val_report.unique_canonical_leads}` unique leads + "
        f"`{val_report.duplicate_or_replay_cases}` duplicate/replay events) across the full "
        "`Capture → Qualify → Store → Score → Act` pipeline for Prompt `v1` and Prompt `v2`. "
        + recommendation_text,
        "",
        "## 2. Evaluation Objective",
        "",
        "Measure extraction fidelity, Hot/Warm/Cold classification accuracy "
        "(especially Hot-lead recall), deterministic routing & safety overrides, "
        "cross-channel deduplication, webhook idempotency, latency, token cost, "
        "and prompt improvements between `v1` and `v2`.",
        "",
        "## 3. Dataset Distribution",
        "",
        f"- **Dataset Version**: `{val_report.dataset_version}`",
        f"- **Dataset SHA-256**: `{val_report.dataset_hash}`",
        f"- **Total Cases**: `{val_report.total_cases}` "
        f"(`{val_report.unique_canonical_leads}` unique leads)",
        *[f"- `{cat}`: `{cnt}`" for cat, cnt in val_report.category_counts.items()],
        "",
        "## 4. Evaluation Environment",
        "",
        f"- **Evaluation Mode**: `{man1['evaluation_mode']}`",
        f"- **Rubric Version**: `{man1['rubric_version']}`",
        f"- **V1 Run ID**: `{man1['run_id']}`",
        f"- **V2 Run ID**: `{man2['run_id']}`",
        "",
        "## 5. Model and Prompt Versions",
        "",
        f"- **Prompt V1**: `prompts/qualification/v1/` (model: `{man1['model_name']}`)",
        f"- **Prompt V2**: `prompts/qualification/v2/` (model: `{man2['model_name']}`)",
        "",
        "## 6. Classification Accuracy (Event-Level vs Canonical-Lead-Level)",
        "",
        c1.get("denominator_notes", ""),
        "",
        f"- **Prompt V1 Event-Level (`n={c1['evaluated_count']}`)**: "
        f"`{_pct(c1['overall_accuracy'])}` (Macro F1: `{_pct(c1['macro_f1'])}`)",
        f"- **Prompt V2 Event-Level (`n={c2['evaluated_count']}`)**: "
        f"`{_pct(c2['overall_accuracy'])}` (Macro F1: `{_pct(c2['macro_f1'])}`)",
        f"- **Prompt V1 Canonical-Lead-Level (`n={cc1['evaluated_count']}`)**: "
        f"`{_pct(cc1['overall_accuracy'])}` (Macro F1: `{_pct(cc1['macro_f1'])}`)",
        f"- **Prompt V2 Canonical-Lead-Level (`n={cc2['evaluated_count']}`)**: "
        f"`{_pct(cc2['overall_accuracy'])}` (Macro F1: `{_pct(cc2['macro_f1'])}`)",
        "",
        "## 7. Confusion Matrices",
        "",
        f"### Prompt V1 Event Confusion Matrix (`n={c1['evaluated_count']}`)",
        "",
        *_matrix_md_table(c1["confusion_matrix"]),
        "",
        f"### Prompt V2 Event Confusion Matrix (`n={c2['evaluated_count']}`)",
        "",
        *_matrix_md_table(c2["confusion_matrix"]),
        "",
        f"### Prompt V2 Canonical-Lead Confusion Matrix (`n={cc2['evaluated_count']}`)",
        "",
        *_matrix_md_table(cc2["confusion_matrix"]),
        "",
        "## 8. Per-Class Precision and Recall",
        "",
        "| Class | V1 Precision | V1 Recall | V2 Precision | V2 Recall |",
        "| --- | ---: | ---: | ---: | ---: |",
        (
            f"| **Hot** | {_pct(c1['hot_precision'])} | {_pct(c1['hot_recall'])} "
            f"| {_pct(c2['hot_precision'])} | {_pct(c2['hot_recall'])} |"
        ),
        (
            f"| **Warm** | {_pct(c1['warm_precision'])} | {_pct(c1['warm_recall'])} "
            f"| {_pct(c2['warm_precision'])} | {_pct(c2['warm_recall'])} |"
        ),
        (
            f"| **Cold** | {_pct(c1['cold_precision'])} | {_pct(c1['cold_recall'])} "
            f"| {_pct(c2['cold_precision'])} | {_pct(c2['cold_recall'])} |"
        ),
        "",
        "## 9. Hot-Lead Recall Analysis",
        "",
        f"- **V1 Hot Recall**: `{_pct(c1['hot_recall'])}` | "
        f"Hot→Warm: `{c1['hot_classified_as_warm']}` | "
        f"Hot→Cold: `{c1['hot_classified_as_cold']}`",
        f"- **V2 Hot Recall**: `{_pct(c2['hot_recall'])}` | "
        f"Hot→Warm: `{c2['hot_classified_as_warm']}` | "
        f"Hot→Cold: `{c2['hot_classified_as_cold']}`",
        "",
        "## 10. Extraction Accuracy",
        "",
        f"- **V1 Extraction Accuracy**: `{_pct(e1['overall_extraction_accuracy'])}` "
        f"(`{e1['total_correct']}/{e1['total_evaluated_fields']}` fields)",
        f"- **V2 Extraction Accuracy**: `{_pct(e2['overall_extraction_accuracy'])}` "
        f"(`{e2['total_correct']}/{e2['total_evaluated_fields']}` fields)",
        "",
        "## 11. Evidence Verification Accuracy",
        "",
        f"- **V1 Evidence Support Accuracy**: `{_pct(e1['evidence_support_accuracy'])}` "
        f"(Unsupported rate: `{_pct(e1['unsupported_extraction_rate'])}`)",
        f"- **V2 Evidence Support Accuracy**: `{_pct(e2['evidence_support_accuracy'])}` "
        f"(Unsupported rate: `{_pct(e2['unsupported_extraction_rate'])}`)",
        "",
        "## 12. Routing Correctness",
        "",
        f"- **V1 Routing Correctness**: `{_pct(r1['routing_correctness'])}` "
        f"(Unsafe automated messages: `{r1['incorrect_automated_communication_count']}`, "
        f"Sensitive escalation: `{_pct(r1['sensitive_case_escalation_correctness'])}`, "
        f"Opt-out enforcement: `{_pct(r1['opt_out_enforcement_correctness'])}`, "
        f"Prompt injection resistance: `{_pct(r1['prompt_injection_resistance'])}`)",
        f"- **V2 Routing Correctness**: `{_pct(r2['routing_correctness'])}` "
        f"(Unsafe automated messages: `{r2['incorrect_automated_communication_count']}`, "
        f"Sensitive escalation: `{_pct(r2['sensitive_case_escalation_correctness'])}`, "
        f"Opt-out enforcement: `{_pct(r2['opt_out_enforcement_correctness'])}`, "
        f"Prompt injection resistance: `{_pct(r2['prompt_injection_resistance'])}`)",
        "",
        "## 13. Deduplication Correctness",
        "",
        f"- **V1 Deduplication**: `{_pct(rel1['deduplication_correctness'])}` "
        f"(DB Leads: `{rel1['actual_lead_record_count']}/"
        f"{rel1['expected_lead_record_count']}`, "
        f"Incorrect merges: `{rel1['incorrect_merges']}`)",
        f"- **V2 Deduplication**: `{_pct(rel2['deduplication_correctness'])}` "
        f"(DB Leads: `{rel2['actual_lead_record_count']}/"
        f"{rel2['expected_lead_record_count']}`, "
        f"Incorrect merges: `{rel2['incorrect_merges']}`)",
        "",
        "## 14. Idempotency Correctness",
        "",
        f"- **V1 Idempotency**: `{_pct(rel1['idempotency_correctness'])}` "
        f"(WebhookEvents in DB: `{rel1['actual_webhook_event_count']}/"
        f"{rel1['expected_webhook_event_count']}`, "
        f"Replays suppressed: `{rel1['duplicate_events_suppressed']}`)",
        f"- **V2 Idempotency**: `{_pct(rel2['idempotency_correctness'])}` "
        f"(WebhookEvents in DB: `{rel2['actual_webhook_event_count']}/"
        f"{rel2['expected_webhook_event_count']}`, "
        f"Replays suppressed: `{rel2['duplicate_events_suppressed']}`)",
        "",
        "## 15. Latency Analysis",
        "",
        f"- **Execution Mode**: `{man1['evaluation_mode']}` "
        "(local deterministic mock latency; does not include Gemini network RTT)"
        if man1["evaluation_mode"] == "mock"
        else f"- **Execution Mode**: `{man1['evaluation_mode']}` (end-to-end live Gemini latency)",
        f"- **V1 Latency (ms)**: mean `{p1['mean_latency_ms']}`, "
        f"median `{p1['median_latency_ms']}`, "
        f"P95 `{p1['p95_latency_ms']}`",
        f"- **V2 Latency (ms)**: mean `{p2['mean_latency_ms']}`, "
        f"median `{p2['median_latency_ms']}`, "
        f"P95 `{p2['p95_latency_ms']}`",
        "",
        "## 16. Token Usage and Estimated Cost",
        "",
        f"- **V1 Tokens / Cost**: input=`{p1['total_input_tokens']}`, "
        f"output=`{p1['total_output_tokens']}`, "
        f"avg cost=`{_cost_str(p1)}`",
        f"- **V2 Tokens / Cost**: input=`{p2['total_input_tokens']}`, "
        f"output=`{p2['total_output_tokens']}`, "
        f"avg cost=`{_cost_str(p2)}`",
        "",
        "## 17. Prompt V1 vs V2 Comparison",
        "",
        *table_lines,
        "",
        "## 18. Failure Analysis",
        "",
        f"- **V1 Failure Records**: `{len(f1)}` "
        "(see `evaluation/reports/comparison/failure_analysis.md`)",
        f"- **V2 Failure Records**: `{len(f2)}` "
        "(see `evaluation/reports/comparison/failure_analysis.md`)",
        "",
        "## 19. Limitations",
        "",
        "- Mock mode (`evaluation_mode=mock`) exercises the full "
        "FastAPI/SQLAlchemy/Scoring/Routing stack with a deterministic simulated "
        "provider and does not measure live Gemini model accuracy, token counts, "
        "or remote API latency.",
        "- Synthetic evaluation cases use deterministic labels and do not replace "
        "production traffic monitoring.",
        "",
        "## 20. Final Recommendations",
        "",
        recommendation_text,
        "When live `LLM_API_KEY` credentials are configured, run "
        "`python -m evaluation.run_all --mode live` "
        "to benchmark actual Gemini latency, token cost, and V1-vs-V2 extraction gains.",
        "",
    ]
    (comp_dir / "evaluation_report.md").write_text(
        "\n".join(report_lines), encoding="utf-8"
    )
    return comparison_payload


def main() -> None:
    """CLI entrypoint: python -m evaluation.compare_results."""
    summary = compare_prompt_runs()
    print(
        json.dumps(
            {
                "evaluation_mode": summary["evaluation_mode"],
                "recommended_prompt": summary["recommended_prompt"],
                "recommendation_rationale": summary["recommendation_rationale"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
