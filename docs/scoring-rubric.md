# LeadFlow AI — Deterministic Lead Scoring Rubric (`lead_scoring_v1`)

## 1. Overview & Design Principles

`LeadScoringEngine` ([scoring_engine.py](file:///D:/LeadFlowAI/app/scoring/scoring_engine.py)) evaluates persisted `Qualification` snapshots using a **100% deterministic Python rubric** ([rubric.py](file:///D:/LeadFlowAI/app/scoring/rubric.py)). The LLM extracts structured evidence and signals; it never assigns numerical scores or overrides routing policies.

---

## 2. Signal Definitions & Weights (Total = 100 Points)

| Signal | Weight | Point Assignment Rules |
| --- | ---: | --- |
| **A. Budget Readiness** | `30` | `30` = explicit budget within configured service price range; `20` = explicit known budget when no commercial price range is configured (or above range); `10` = unknown or conflicting budget; `0` = below configured minimum threshold |
| **B. Timeline Urgency** | `25` | `25` = `immediate` or `within_30_days`; `20` = `one_to_three_months`; `12` = `three_to_six_months`, `unknown`, or `conflicting`; `8` = `more_than_six_months` or `flexible` |
| **C. Requirement Clarity** | `20` | `20` = clear `business_need` + `service_category`/`requirement_summary`; `12` = partially defined requirement; `5` = vague or unspecified requirement; `0` = confirmed out-of-scope / irrelevant |
| **D. Decision Authority** | `15` | `15` = confirmed decision-maker (`yes`); `8` = purchasing influencer; `5` = `unknown`; `2` = explicitly not involved (`no`) |
| **E. Purchase Intent** | `10` | `10` = `high`; `7` = `medium`; `5` = `unknown`; `2` = `low` |

---

## 3. Classification Thresholds & Product Assumptions

| Classification | Score Range | Operational Meaning |
| --- | --- | --- |
| **HOT** | `75 – 100` | High-intent qualified opportunity eligible for consultation invitation (`hot_consultation`). |
| **WARM** | `40 – 74` | Genuine commercial interest with missing details eligible for targeted clarification (`warm_followup`). |
| **COLD** | `0 – 39` | Non-buying, distant, or out-of-scope enquiry eligible for parking / low-touch nurture (`cold_park`). |

> **Initial Assumption Notice**: `lead_scoring_v1` weights, thresholds, and empty default `budget_ranges={}` are initial baseline assumptions—not externally calibrated Prewise commercial pricing criteria. Known budgets score `20/30` unless `budget_ranges` is explicitly configured.

---

## 4. Unknown-Value & Separated Confidence Policy

LeadFlow AI maintains strict separation across four measures:
1. **Lead Quality Score (`0–100`)**: Commercial opportunity strength. Unknown `budget` (`10`), `timeline` (`12`), `decision_maker` (`5`), and `intent` (`5`) default conservatively without guessing.
2. **Extraction Confidence (`0–1`, `assess_extraction_confidence`)**: Measures schema validity, signal extraction, and verified evidence grounding rather than budget size.
3. **Classification Decision Confidence (`0–1`)**: Measures certainty of the `HOT / WARM / COLD` assignment (threshold margin proximity and whether evidence supports the tier).
4. **Scoring Decision Confidence (`0–1`, `assess_scoring_confidence`)**: Operational gate compared against `SCORING_CONFIDENCE_THRESHOLD` (`0.70`).
   - **Explicit Cold vs. Ambiguous Review**: A verified out-of-scope or explicit `purchase_intent=low` enquiry (e.g., student request, spam, unrelated hardware repair) retains `>= 0.70` Cold classification confidence even without a stated budget/timeline, whereas vague/short enquiries with `purchase_intent=unknown` or weak requirement clarity (`< 12` pts) drop below `0.70` and route to human review.
   - **Reliability Penalties**: Source conflicts (`-0.20`), unverified/rejected evidence (`-0.15`), zero verified evidence (`-0.15`), and schema repair (`-0.08`) preserve human-review escalation.

---

## 5. Sensitive-Case Overrides & Example Calculation

**Strict Precedence**:
1. **Opt-out** (`opt_out_requested`) → Communication suppressed (`opted_out`).
2. **Sensitive Cases** (`legal_threat`, `abusive_content`, `complaint`, `human_requested`) → Immediate `HumanHandoff`.
3. **Source Conflict / Confidence `< 0.70`** → `HumanHandoff` review queue.
4. **Tier Action**: `HOT` / `WARM` / `COLD` automated workflow (subject to `MAX_AUTOMATED_MESSAGES_PER_LEAD=3`).

**Example (`HOT = 90/100`)**: Known `250000 INR` budget (`20/30`, unconfigured price band) + `"Within 30 days"` (`25/25`) + clear AI support chatbot & category (`20/20`) + Founder authority (`15/15`) + High intent (`10/10`) = **`90/100 (HOT)`**, `rubric_version="lead_scoring_v1"`.
