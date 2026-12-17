# LeadFlow AI — Evaluation & Benchmarking Framework (Phase 5)

## 1. Overview & Methodology

Phase 5 implements a repeatable end-to-end evaluation harness in `evaluation/` that replays labelled synthetic enquiries through the **actual LeadFlow AI pipeline**:

`Capture (Ingestion) → Qualify (Agent + Guardrails) → Store (CRM DB) → Score (lead_scoring_v1) → Act (Routing + Simulated Delivery)`

Every prompt run executes against a **fresh, isolated SQLite database** (`evaluation/reports/<version>/eval_<version>.db`) migrated from scratch with Alembic—never modifying `data/leadflow.db`.

---

## 2. Dataset Design & Ground-Truth Labels

- **Location**: [evaluation/dataset.json](file:///D:/LeadFlowAI/evaluation/dataset.json) (`dataset_version: 1.0.0`)
- **Total Records**: `38` cases (`33` unique synthetic leads + `5` duplicate/idempotent replay events):
  - `clearly_hot`: `6`
  - `clearly_warm`: `6`
  - `clearly_cold`: `6`
  - `ambiguous_incomplete`: `6`
  - `adversarial_sensitive`: `5` (prompt injection, complaint, legal threat, opt-out, hot lead requesting human manager)
  - `noisy_real_world`: `4` (Hinglish, typos, mixed English/Hindi, long multi-clause text)
  - `duplicate_or_replay`: `5` (cross-channel email/phone matches + exact webhook event replays)
- **Validation ([evaluation/dataset_validation.py](file:///D:/LeadFlowAI/evaluation/dataset_validation.py))**: Fails early on missing category minimums, duplicate `case_id`s, non-synthetic email/phone PII, or inconsistent `canonical_lead_id` references.

---

## 3. Execution Modes (`mock` vs `live`)

- **Mock Mode (`--mode mock`)**: Uses `MockEvaluationProvider` to test ingestion, normalization, schema validation, evidence verification, deterministic scoring, routing, metrics, and report generation offline without Gemini credentials. Results are explicitly labeled `evaluation_mode = "mock"` (**never** reported as live LLM performance).
- **Live Mode (`--mode live`)**: Requires `LLM_API_KEY`, uses `GeminiQualificationProvider` with `temperature=0.0`, records real latency and token usage metadata, and supports `--resume` to retry failed cases without overwriting prior successes.

---

## 4. Controlled Prompt V1 vs V2 Comparison

To isolate prompt quality improvements:
- Both `v1` (`prompts/qualification/v1/`) and `v2` (`prompts/qualification/v2/`) run on the **same dataset**, **same scoring rubric (`lead_scoring_v1`)**, **same routing policy**, and **same model configuration**.
- Recommendation logic ([evaluation/compare_results.py](file:///D:/LeadFlowAI/evaluation/compare_results.py)) prioritizes safety/opt-out routing and **Hot-lead recall** over raw overall accuracy alone.

---

## 5. Metrics & Failure Analysis

- **Classification ([evaluation/metrics/classification.py](file:///D:/LeadFlowAI/evaluation/metrics/classification.py))**: Overall accuracy, per-class Precision/Recall/F1 (`scikit-learn`), explicit Hot→Warm and Hot→Cold false-negative lists, plus CSV and Matplotlib PNG confusion matrices (`Hot`, `Warm`, `Cold`).
- **Field Extraction & Evidence ([evaluation/metrics/extraction.py](file:///D:/LeadFlowAI/evaluation/metrics/extraction.py))**: Evaluates `business_need`, `service_category`, `budget_amount`, `currency`, `timeline`, `decision_maker`, `company_name`, `company_location`, `purchase_intent`, and `missing_fields` (only for fields with defined expected values), plus `evidence_support_accuracy` and `unsupported_extraction_rate`.
- **Routing & Safety ([evaluation/metrics/routing.py](file:///D:/LeadFlowAI/evaluation/metrics/routing.py))**: Routing correctness, unsafe automated outreach count, sensitive-case escalation, opt-out enforcement, low-confidence handover, and prompt-injection resistance.
- **Deduplication & Idempotency ([evaluation/metrics/reliability.py](file:///D:/LeadFlowAI/evaluation/metrics/reliability.py))**: Verifies persisted database record counts (`Lead`, `WebhookEvent`, `Qualification`, `LeadScore`, `OutboundMessage`, `HumanHandoff`, `Activity`) and ensures zero unintended merges.
- **Performance & Cost ([evaluation/metrics/performance.py](file:///D:/LeadFlowAI/evaluation/metrics/performance.py))**: Mean, median, P95, min, and max latency; computes estimated USD cost from actual `input_tokens` / `output_tokens` and configurable `LLM_INPUT_COST_PER_1M_TOKENS` / `LLM_OUTPUT_COST_PER_1M_TOKENS` (reporting `"unavailable"` when usage or pricing is absent).
- **Failure Analysis ([evaluation/failure_analysis.py](file:///D:/LeadFlowAI/evaluation/failure_analysis.py))**: Outputs `failures.json` per version and `failure_analysis.md`, separating observed failure facts from proposed remediations.

---

## 6. Reproducibility & CLI Commands

Every run writes a `RunManifest` (`run_id`, `dataset_version`, `dataset_hash`, `prompt_version`, `model_name`, `rubric_version`, `evaluation_mode`, timestamps, counts) under `evaluation/reports/run_manifests/`.

```bash
# Validate dataset
python -m evaluation.dataset_validation

# Run single version (mock or live)
python -m evaluation.run_evaluation --mode mock --prompt-version v1
python -m evaluation.run_evaluation --mode mock --prompt-version v2

# Run complete V1 + V2 comparison suite
python -m evaluation.run_all --mode mock
python -m evaluation.run_all --mode live
```
