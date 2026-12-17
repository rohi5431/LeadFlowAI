# LeadFlow AI — Prompt V1 vs V2 Comparison (MOCK)

> **Execution Mode Notice (`MOCK`)**: These metrics come from deterministic simulated pipeline execution (`MockEvaluationProvider`), not live Gemini API calls.

- **Dataset Version**: `1.0.0` (`6c6417ecb0e6...`)
- **V1 Run ID**: `mock_v1_20261217T153414Z` (model: `mock-simulated-v1`)
- **V2 Run ID**: `mock_v2_20261217T153421Z` (model: `mock-simulated-v2`)

## Comparison Table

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

## Recommendation

Prompt V2 is recommended based on Hot-lead recall (V1=81.82% vs V2=100.00%), routing correctness (V1=91.67% vs V2=100.00%), extraction accuracy (V1=89.63% vs V2=97.56%), and preserved safety/opt-out enforcement.
