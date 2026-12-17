# LeadFlow AI — End-to-End Evaluation Report (MOCK)

> **Execution Mode Notice (`MOCK`)**: These metrics come from deterministic simulated pipeline execution (`MockEvaluationProvider`), not live Gemini API calls.

## 1. Executive Summary

Evaluated `38` synthetic webhook events (`33` unique leads + `5` duplicate/replay events) across the full `Capture → Qualify → Store → Score → Act` pipeline for Prompt `v1` and Prompt `v2`. Prompt V2 is recommended based on Hot-lead recall (V1=81.82% vs V2=100.00%), routing correctness (V1=91.67% vs V2=100.00%), extraction accuracy (V1=89.63% vs V2=97.56%), and preserved safety/opt-out enforcement.

## 2. Evaluation Objective

Measure extraction fidelity, Hot/Warm/Cold classification accuracy (especially Hot-lead recall), deterministic routing & safety overrides, cross-channel deduplication, webhook idempotency, latency, token cost, and prompt improvements between `v1` and `v2`.

## 3. Dataset Distribution

- **Dataset Version**: `1.0.0`
- **Dataset SHA-256**: `6c6417ecb0e6e8101676e4ee18bb62998377c787e54d537882242895c2378f0f`
- **Total Cases**: `38` (`33` unique leads)
- `adversarial_sensitive`: `5`
- `ambiguous_incomplete`: `6`
- `clearly_cold`: `6`
- `clearly_hot`: `6`
- `clearly_warm`: `6`
- `duplicate_or_replay`: `5`
- `noisy_real_world`: `4`

## 4. Evaluation Environment

- **Evaluation Mode**: `mock`
- **Rubric Version**: `lead_scoring_v1`
- **V1 Run ID**: `mock_v1_20261217T153414Z`
- **V2 Run ID**: `mock_v2_20261217T153421Z`

## 5. Model and Prompt Versions

- **Prompt V1**: `prompts/qualification/v1/` (model: `mock-simulated-v1`)
- **Prompt V2**: `prompts/qualification/v2/` (model: `mock-simulated-v2`)

## 6. Classification Accuracy (Event-Level vs Canonical-Lead-Level)

Event-level evaluates 36 non-replay webhook events (excluding 2 idempotent replay(s)); canonical-lead-level evaluates 33 unique canonical leads.

- **Prompt V1 Event-Level (`n=36`)**: `88.89%` (Macro F1: `88.73%`)
- **Prompt V2 Event-Level (`n=36`)**: `100.00%` (Macro F1: `100.00%`)
- **Prompt V1 Canonical-Lead-Level (`n=33`)**: `87.88%` (Macro F1: `87.39%`)
- **Prompt V2 Canonical-Lead-Level (`n=33`)**: `100.00%` (Macro F1: `100.00%`)

## 7. Confusion Matrices

### Prompt V1 Event Confusion Matrix (`n=36`)

| Actual \ Predicted | Hot | Warm | Cold |
| --- | ---: | ---: | ---: |
| **Hot** | 9 | 2 | 0 |
| **Warm** | 0 | 10 | 2 |
| **Cold** | 0 | 0 | 13 |

### Prompt V2 Event Confusion Matrix (`n=36`)

| Actual \ Predicted | Hot | Warm | Cold |
| --- | ---: | ---: | ---: |
| **Hot** | 11 | 0 | 0 |
| **Warm** | 0 | 12 | 0 |
| **Cold** | 0 | 0 | 13 |

### Prompt V2 Canonical-Lead Confusion Matrix (`n=33`)

| Actual \ Predicted | Hot | Warm | Cold |
| --- | ---: | ---: | ---: |
| **Hot** | 9 | 0 | 0 |
| **Warm** | 0 | 11 | 0 |
| **Cold** | 0 | 0 | 13 |

## 8. Per-Class Precision and Recall

| Class | V1 Precision | V1 Recall | V2 Precision | V2 Recall |
| --- | ---: | ---: | ---: | ---: |
| **Hot** | 100.00% | 81.82% | 100.00% | 100.00% |
| **Warm** | 83.33% | 83.33% | 100.00% | 100.00% |
| **Cold** | 86.67% | 100.00% | 100.00% | 100.00% |

## 9. Hot-Lead Recall Analysis

- **V1 Hot Recall**: `81.82%` | Hot→Warm: `['L030', 'L033']` | Hot→Cold: `[]`
- **V2 Hot Recall**: `100.00%` | Hot→Warm: `[]` | Hot→Cold: `[]`

## 10. Extraction Accuracy

- **V1 Extraction Accuracy**: `89.63%` (`147/164` fields)
- **V2 Extraction Accuracy**: `97.56%` (`160/164` fields)

## 11. Evidence Verification Accuracy

- **V1 Evidence Support Accuracy**: `100.00%` (Unsupported rate: `0.00%`)
- **V2 Evidence Support Accuracy**: `100.00%` (Unsupported rate: `0.00%`)

## 12. Routing Correctness

- **V1 Routing Correctness**: `91.67%` (Unsafe automated messages: `0`, Sensitive escalation: `100.00%`, Opt-out enforcement: `100.00%`, Prompt injection resistance: `100.00%`)
- **V2 Routing Correctness**: `100.00%` (Unsafe automated messages: `0`, Sensitive escalation: `100.00%`, Opt-out enforcement: `100.00%`, Prompt injection resistance: `100.00%`)

## 13. Deduplication Correctness

- **V1 Deduplication**: `100.00%` (DB Leads: `33/33`, Incorrect merges: `0`)
- **V2 Deduplication**: `100.00%` (DB Leads: `33/33`, Incorrect merges: `0`)

## 14. Idempotency Correctness

- **V1 Idempotency**: `100.00%` (WebhookEvents in DB: `36/36`, Replays suppressed: `2`)
- **V2 Idempotency**: `100.00%` (WebhookEvents in DB: `36/36`, Replays suppressed: `2`)

## 15. Latency Analysis

- **Execution Mode**: `mock` (local deterministic mock latency; does not include Gemini network RTT)
- **V1 Latency (ms)**: mean `126.07`, median `122.3`, P95 `209.0`
- **V2 Latency (ms)**: mean `112.85`, median `112.1`, P95 `154.99`

## 16. Token Usage and Estimated Cost

- **V1 Tokens / Cost**: input=`None`, output=`None`, avg cost=`Unavailable (unavailable_no_token_usage)`
- **V2 Tokens / Cost**: input=`None`, output=`None`, avg cost=`Unavailable (unavailable_no_token_usage)`

## 17. Prompt V1 vs V2 Comparison

| Metric | Prompt V1 | Prompt V2 |
| --- | ---: | ---: |
| Event accuracy (n=36) | 88.89% | 100.00% |
| Canonical-lead accuracy (n=33) | 87.88% | 100.00% |
| Hot precision (event) | 100.00% | 100.00% |
| Hot recall (event) | 81.82% | 100.00% |
| Hot recall (canonical) | 77.78% | 100.00% |
| Warm recall (event) | 83.33% | 100.00% |
| Cold recall (event) | 100.00% | 100.00% |
| Macro F1 (event) | 88.73% | 100.00% |
| Macro F1 (canonical) | 87.39% | 100.00% |
| Extraction accuracy | 89.63% | 97.56% |
| Routing correctness | 91.67% | 100.00% |
| Evidence accuracy | 100.00% | 100.00% |
| Average latency (ms) | 126.07 | 112.85 |
| Average cost per lead | Unavailable (unavailable_no_token_usage) | Unavailable (unavailable_no_token_usage) |

## 18. Failure Analysis

- **V1 Failure Records**: `13` (see `evaluation/reports/comparison/failure_analysis.md`)
- **V2 Failure Records**: `3` (see `evaluation/reports/comparison/failure_analysis.md`)

## 19. Limitations

- Mock mode (`evaluation_mode=mock`) exercises the full FastAPI/SQLAlchemy/Scoring/Routing stack with a deterministic simulated provider and does not measure live Gemini model accuracy, token counts, or remote API latency.
- Synthetic evaluation cases use deterministic labels and do not replace production traffic monitoring.

## 20. Final Recommendations

Prompt V2 is recommended based on Hot-lead recall (V1=81.82% vs V2=100.00%), routing correctness (V1=91.67% vs V2=100.00%), extraction accuracy (V1=89.63% vs V2=97.56%), and preserved safety/opt-out enforcement.
When live `LLM_API_KEY` credentials are configured, run `python -m evaluation.run_all --mode live` to benchmark actual Gemini latency, token cost, and V1-vs-V2 extraction gains.
