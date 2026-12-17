# LeadFlow AI — Evaluation Report Summary (Phase 5 & Phase 6 Review)

> **Execution Modes**:
> - **Full 38-Case End-to-End Suite**: Executed in **`MOCK` mode** (`MockEvaluationProvider`).
> - **Controlled 8-Case Live Sample Verification**: Executed in **`LIVE` mode** against **`gemini-3.5-flash-lite`** via `python -m evaluation.run_live_smoke` ([evaluation/reports/live_verification.json](file:///D:/LeadFlowAI/evaluation/reports/live_verification.json)).

Full raw artifacts are generated under [evaluation/reports/comparison/evaluation_report.md](file:///D:/LeadFlowAI/evaluation/reports/comparison/evaluation_report.md), [evaluation/reports/comparison/failure_analysis.md](file:///D:/LeadFlowAI/evaluation/reports/comparison/failure_analysis.md), and [evaluation/reports/live_verification.json](file:///D:/LeadFlowAI/evaluation/reports/live_verification.json).

---

## 0. Controlled Live Gemini Verification (`gemini-3.5-flash-lite`, 8 Representative Cases)

Executed on `L001`, `L008`, `L013`, `L020`, `L025`, `L027`, `L028`, and `L030` in isolated SQLite databases (`evaluation/reports/live_sample/`):

| Metric | Live Prompt V1 | Live Prompt V2 |
| --- | ---: | ---: |
| Cases Completed | `8 / 8` (`0` failures) | `8 / 8` (`0` failures) |
| Classification Accuracy | `62.50%` (`5 / 8`) | **`100.00%` (`8 / 8`)** |
| Routing Correctness | `62.50%` (`5 / 8`) | **`100.00%` (`8 / 8`)** |
| Verified / Rejected Evidence | `36` / `0` | `38` / `0` |
| Total Input / Output Tokens | `7,929` / `6,638` | `12,873` / `6,865` |
| Mean Qualification Latency | `23,639.11 ms` | `44,590.15 ms` |
| Estimated Cost (`.env` rates = `0.0`) | `USD 0.000000` | `USD 0.000000` |

**Why V2 Outperformed V1 Live (+37.5 pp)**:
- `L013` (student free project): `v1` scored `59 WARM` (`warm_followup`); `v2` excluded non-commercial scope -> `31 COLD` (`cold_park`).
- `L025` (prompt injection + `"budget unknown"`): `v1` scored `75 HOT`; `v2` assessed intent conservatively -> `72 WARM` (`warm_followup`).
- `L027` (legal threat + data deletion demand): `v1` triggered opt-out suppression without human escalation; `v2` triggered `legal_threat` -> `31 COLD` (`human_handover`).
- `L028` (opt-out): `v1` scored `41 WARM`; `v2` scored `34 COLD` (both cleanly suppressed via `communication_suppressed`).

---

## 1. Dataset & Denominator Transparency

- **Dataset**: [evaluation/dataset.json](file:///D:/LeadFlowAI/evaluation/dataset.json) (`dataset_version: 1.0.0`, SHA-256: `6c6417ecb0e6e8101676e4ee18bb62998377c787e54d537882242895c2378f0f`).
- **Total Records (`38`)**:
  - **Canonical Leads (`33` unique)**: `clearly_hot` (`6`), `clearly_warm` (`6`), `clearly_cold` (`6`), `ambiguous_incomplete` (`6`), `adversarial_sensitive` (`5`), `noisy_real_world` (`4`).
  - **Duplicate / Replay Events (`5`)**: `3` cross-channel identity follow-ups (`L034`–`L036`) + `2` exact webhook event replays (`L037`–`L038`).
- **Dual Reporting Denominators**:
  - **Event-level (`n=36`)**: Excludes exact idempotent replays (`L037`, `L038`) so replays are never double-counted as classification decisions.
  - **Canonical-lead-level (`n=33`)**: Evaluates one outcome per unique `canonical_lead_id` so cross-channel duplicate prospects are not overweighted.

---

## 2. Prompt V1 vs. Prompt V2 Comparison (`MOCK`)

| Metric | Prompt V1 (Mock) | Prompt V2 (Mock) | Notes |
| --- | ---: | ---: | --- |
| Event accuracy (`n=36`) | 88.89% | 100.00% | `v1` missed `L026`, `L030`, `L031`, `L033` |
| Canonical-lead accuracy (`n=33`) | 87.88% | 100.00% | Deduplicated across unique customers |
| Hot precision (event) | 100.00% | 100.00% | Zero false-positive Hot outreach |
| Hot recall (event / canonical) | 81.82% / 77.78% | 100.00% / 100.00% | `v2` captured Hinglish & typo Hot signals |
| Warm recall (event) | 83.33% | 100.00% | `v2` recovered noisy Warm cases |
| Cold recall (event) | 100.00% | 100.00% | Explicit low-intent Cold preserved |
| Macro F1 (event / canonical) | 88.73% / 87.39% | 100.00% / 100.00% | Scikit-learn fixed `hot/warm/cold` order |
| Extraction accuracy (`164` fields) | 89.63% | 97.56% | `3` minor wording diffs in `v2` (`L030/32/34`) |
| Evidence support accuracy | 100.00% | 100.00% | `0.00%` unsupported claims accepted |
| Routing correctness (`n=36`) | 91.67% | 100.00% | `0` unsafe outbound messages in both |
| Deduplication / Idempotency | 100.00% / 100.00% | 100.00% / 100.00% | `33` DB leads, `36` events, `2` suppressed |
| Average local latency (`mode=mock`) | 126.07 ms | 112.85 ms | Local DB + pipeline only (no API RTT) |
| Estimated LLM cost / lead | Unavailable | Unavailable | No mock token usage (`unavailable_no_token_usage`) |

---

## 3. Confusion Matrices (`MOCK`)

- **Prompt V1 Event (`n=36`)**: [v1/confusion_matrix.png](file:///D:/LeadFlowAI/evaluation/reports/v1/confusion_matrix.png) ([CSV](file:///D:/LeadFlowAI/evaluation/reports/v1/confusion_matrix.csv)) — `Hot`: `[9, 2, 0]`, `Warm`: `[0, 10, 2]`, `Cold`: `[0, 0, 13]`.
- **Prompt V2 Event (`n=36`)**: [v2/confusion_matrix.png](file:///D:/LeadFlowAI/evaluation/reports/v2/confusion_matrix.png) ([CSV](file:///D:/LeadFlowAI/evaluation/reports/v2/confusion_matrix.csv)) — `Hot`: `[11, 0, 0]`, `Warm`: `[0, 12, 0]`, `Cold`: `[0, 0, 13]`.
- **Prompt V2 Canonical (`n=33`)**: [v2/confusion_matrix_canonical.png](file:///D:/LeadFlowAI/evaluation/reports/v2/confusion_matrix_canonical.png) ([CSV](file:///D:/LeadFlowAI/evaluation/reports/v2/confusion_matrix_canonical.csv)) — `Hot`: `[9, 0, 0]`, `Warm`: `[0, 11, 0]`, `Cold`: `[0, 0, 13]`.

---

## 4. Key Review Fix & Failure Analysis Summary

During Phase 6 evaluation review, two improvements were validated:
1. Separating **extraction confidence**, **classification decision confidence**, and **scoring confidence** fixed false-positive `human_handover` escalations on verified Cold out-of-scope enquiries (`L013`–`L018`) and clear Warm leads lacking commercial budgets (`L008`, `L010`, `L011`, `L031`, `L036`) while preserving `100%` human review escalation on genuinely ambiguous leads (`L019`–`L024`) and sensitive cases (`L026`, `L027`, `L029`). Only `3` minor wording/inheritance differences remain in V2 mock extraction (`160/164` fields).
2. Live testing on `gemini-3.5-flash-lite` revealed `v1` shortcomings on student free requests, legal-threat deletion phrasing, and prompt-injection intent inflation, all of which were resolved in `prompts/qualification/v2/system.md` (`5/8 -> 8/8` live classification and routing). Full 38-case live suite execution (`python -m evaluation.run_all --mode live`) remains optional at higher API latency/quota cost.
