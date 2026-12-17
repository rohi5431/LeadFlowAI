# LeadFlow AI — Gemini-Powered AI Qualification Agent (Phase 3)

## 1. Qualification Architecture

Phase 3 adds a modular, evidence-backed **AI Qualification Agent** on top of the Phase 1/2 foundation without implementing lead scoring, routing, or outbound delivery.

```mermaid
flowchart TD
    A["POST /api/v1/leads/{lead_id}/qualify"] --> B["QualificationContextBuilder"]
    B --> C["Load Versioned Prompts (v1)"]
    C --> D["Deterministic Guardrails"]
    C --> E["QualificationProvider (Gemini Interactions API)"]
    E --> F["JSON Parse & Pydantic Validation"]
    F -->|Invalid JSON/Schema| G["One Schema Repair Attempt"]
    G -->|Valid| H["Evidence Verification & Precedence"]
    G -->|Still Invalid| X["Rollback + FailedEvent + HTTP 502"]
    F -->|Valid| H
    H --> I["Deterministic Heuristic Confidence"]
    I --> J["Clarification Questions (<= 2)"]
    J --> K["Persist Qualification Snapshot & Activities"]
    K --> L["QualificationRunResponse"]
    E -->|Auth / Missing Key| Y["Rollback + FailedEvent + HTTP 503"]
    E -->|Timeout / Exhausted Retries| X
```

---

## 2. Gemini Integration & Provider Abstraction

- **Provider Protocol (`app/providers/base.py`)**: `QualificationProvider` defines `generate_structured_extraction(...)` and `repair_structured_extraction(...)`, decoupling `QualificationAgent` and `QualificationService` from any single vendor SDK.
- **Gemini Provider (`app/providers/gemini_provider.py`)**:
  - Uses the official `google-genai` SDK (`genai.Client(api_key=...)`) and `client.interactions.create(...)`.
  - Passes `QualificationExtraction.model_json_schema()` via `response_format={"type": "text", "mime_type": "application/json", "schema": ...}` with `response_mime_type="application/json"` and `generation_config={"temperature": 0.0}`.
  - Configured via `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT_SECONDS`, and `LLM_MAX_RETRIES` in `app/core/config.py`.
  - Captures `interaction.output_text`, `interaction.model`, and `interaction.usage` token counts when available.

---

## 3. Structured Output & Pydantic Validation

`QualificationExtraction` (`app/schemas/qualification.py`) enforces `extra="forbid"` across nested models and enums:
- **Business Requirement**: `business_need`, `service_category`, `requirement_summary`
- **Budget**: `budget_amount` (finite non-negative `Decimal`), `currency`, `budget_period`, `budget_status` (`known` | `unknown` | `conflicting`)
- **Timeline**: `raw_timeline`, `normalized_timeline` (`immediate`, `within_30_days`, `one_to_three_months`, `three_to_six_months`, `more_than_six_months`, `flexible`, `unknown`), `timeline_status`
- **Authority & Intent**: `decision_maker` (`yes` | `no` | `unknown`), `purchase_intent` (`low` | `medium` | `high` | `unknown`)
- **Business & Contact Info**: `company_name`, `company_location`, `country`, `industry`, `name`, `email`, `phone`
- **Missing Info, Clarifications & Evidence**: `missing_fields`, `clarification_questions` (`<= 2`), `evidence` (`EvidenceItem[]`)
- **Risk Signals**: `complaint`, `legal_threat`, `abusive_content`, `human_requested`, `opt_out_requested`, `prompt_injection_attempt`, plus `review_reasons`.

If initial output fails JSON parsing or Pydantic validation, `QualificationAgent` performs **at most one** schema repair attempt before failing cleanly.

---

## 4. Prompt Version Management

Versioned prompts live under `prompts/qualification/`:
- `prompts/qualification/v1/system.md`: Defines role, strict evidence-only extraction, untrusted data handling, prompt-injection defense, and scope boundaries (no Hot/Warm/Cold scoring, no external actions, no promises).
- `prompts/qualification/v1/extraction.md`: Renders verified CRM context, authoritative structured source fields, conflict notes, historical qualification summaries, and clearly delimited `<<<UNTRUSTED_CUSTOMER_MESSAGE>>>` text.

Every `Qualification` row persists `prompt_version` (`"v1"` by default via `QUALIFICATION_PROMPT_VERSION`), enabling side-by-side `v2` evaluation in future phases.

---

## 5. Data Precedence, Evidence Verification & Confidence

- **Data Precedence (`app/agents/extraction_parser.py`)**:
  1. Verified structured form fields (`website_form.budget`, `website_form.timeline`).
  2. Verified CRM contact fields (`name`, `email`, `phone`, `company`).
  3. Verified message evidence (`original_message` / `instagram_metadata`).
  - Conflicting structured observations across trusted submissions mark `budget_status` or `timeline_status` as `conflicting`, preserve both observations in `extracted_fields.conflicts`, and add the field to `missing_fields` and `review_reasons`.
- **Evidence Verification**:
  - `original_message` items must contain a verbatim `exact_quote` matching `context.original_message` (whitespace/case normalized).
  - `website_form`, `instagram_metadata`, and `verified_crm` items are checked against stored context values.
  - Fabricated or unsupported claims are rejected, and affected LLM-extracted fields are downgraded to `None`/`unknown`.
- **Confidence Calculation (`app/agents/confidence.py`)**:
  - Derives `extraction_confidence` in `[0.0, 1.0]` deterministically from requirement extraction, commercial field completeness, verified evidence ratio, schema repair penalties, conflict penalties, rejected-evidence penalties, unknown decision-maker adjustment, and prompt-injection flags.
  - Explicitly documented (`is_calibrated_probability=False`) as an initial heuristic confidence measure, separate from future lead-scoring confidence.

---

## 6. Clarification Logic, Guardrails & Failure Handling

- **Clarification Questions (`app/agents/clarification.py`)**: Generates up to 2 natural follow-up questions for critical missing/conflicting fields, suppresses redundant questions for fields already known in structured sources, and suppresses follow-up questions when `opt_out_requested` or `legal_threat` is active.
- **Guardrails (`app/core/guardrails.py`)**: Deterministic regex checks detect prompt injections, legal threats, complaints, abusive language, human requests, and opt-out requests independently of the LLM; deterministic flags cannot be suppressed by LLM output. Email/phone values are masked in structured logs (`mask_email`, `mask_phone`).
- **Failure Handling (`app/providers/gemini_provider.py`, `app/services/qualification_service.py`)**:
  - Transient errors/timeouts retry with bounded exponential backoff via Tenacity (`LLM_MAX_RETRIES`).
  - Permanent auth/config/bad-request errors (`401`, `403`, `400`, `404`, `422`) are **never** retried.
  - Failed runs roll back partial qualification writes, commit a `FailedEvent` + `qualification.failed` activity, and return sanitized HTTP `502` or `503` responses without exposing API keys or stack traces.

---

## 7. Database Persistence & API Usage

- Added nullable `webhook_event_id` FK (`ON DELETE SET NULL`) to `qualifications` via Alembic revision `d9eaed1e399a`.
- Preserves immutable qualification snapshots (never overwriting prior runs) and logs `qualification.started`, `qualification.completed`, `qualification.clarification_needed`, and `qualification.failed` activities.
- Endpoints:
  - `POST /api/v1/leads/{lead_id}/qualify` (optional `{"webhook_event_id": ...}`; defaults to latest eligible unqualified `WebhookEvent`)
  - `GET /api/v1/leads/{lead_id}/qualifications`
  - `GET /api/v1/qualifications/{qualification_id}`

---

## 8. Testing & Known Limitations

- All standard tests run deterministically with isolated in-memory SQLite and scripted/mocked `QualificationProvider` dependencies—no real Gemini API key is required.
- **Known Limitations**:
  - Heuristic `extraction_confidence` is uncalibrated (`v1`) and requires labeled evaluation data for calibration.
  - Deterministic guardrail regex patterns cover common English phrasing; multi-language/nuanced edge cases rely on combined LLM + human review.
  - Lead scoring (Hot/Warm/Cold), automated follow-up delivery, and human routing workflows belong to Phase 4+.
