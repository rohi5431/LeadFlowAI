# LeadFlow AI — Agentic AI Lead Qualification & Automation Platform

**LeadFlow AI** is an end-to-end B2B lead qualification and automation platform built for the **Prewise Digital AI Engineer Evaluation Assignment**. It captures unstructured inbound enquiries across Instagram webhooks and website contact forms, extracts verified evidence-backed business signals using Gemini AI, scores commercial fit deterministically (`lead_scoring_v1`), enforces safety guardrails, simulates personalized outreach or routes edge cases to human review, and ships with a React/TypeScript SaaS dashboard plus a reproducible evaluation suite.

---

## Implementation & Verification Status

| Component | Status | Notes |
| --- | --- | --- |
| **Phase 1: Backend Foundation** | Complete | FastAPI factory, Pydantic Settings, SQLAlchemy 2.0, 8 ORM entities, Alembic migrations, centralized sanitized error handlers |
| **Phase 2: Lead Ingestion & CRM** | Complete | Instagram & Website webhooks, canonical normalization, DB idempotency, cross-channel deduplication (`409` conflict handling), CRM APIs |
| **Phase 3: AI Qualification Agent** | Complete | `google-genai` (`client.interactions.create`), Pydantic JSON schema validation, verbatim evidence verification, repair pass, `v1`/`v2` prompt packs, guardrails |
| **Phase 4: Deterministic Scoring & Routing** | Complete | `lead_scoring_v1` (0–100), separated confidence assessment, strict override precedence, simulated templates, action idempotency, rate limits, `HumanHandoff` queue |
| **Phase 5: Evaluation & Prompt Comparison** | Complete | Validated 38-case dataset (`33` canonical leads + `5` duplicate/replay), full `MOCK` V1 vs V2 comparison, confusion matrices, failure analysis + **8-case `LIVE` Gemini (`gemini-3.5-flash-lite`) verification** |
| **Phase 6: SaaS Dashboard & Final Polish** | Complete | Separated classification/scoring confidence, dual event/canonical denominators, React/TypeScript SaaS UI, Mini PRD, Reflection, Demo Script |

---

## Key Features

- **Multi-Channel Lead Capture**: Normalizes Instagram DMs (where email/phone may be absent) and website contact forms into a single `NormalizedLead` schema with SHA-256 payload hashing.
- **Webhook Idempotency & Cross-Channel Deduplication**: Database unique constraint `(source, external_event_id)` eliminates duplicate replay processing; deterministic matching (`normalized_email → normalized_phone → prior Instagram sender_id`) merges cross-channel prospects while flagging conflicting identities (`HTTP 409`).
- **Evidence-Verified Gemini Qualification**: Authoritative `Website Form > Verified CRM > Customer Message` data precedence, verbatim quote checks rejecting unverified LLM extractions, single schema repair loop, and `tenacity` retries.
- **Deterministic Lead Scoring & Separated Confidence**: Five transparent weighted signals (`Budget 30`, `Timeline 25`, `Clarity 20`, `Authority 15`, `Intent 10`) paired with distinct **extraction**, **classification**, and **scoring** heuristic confidence scores (`SCORING_CONFIDENCE_THRESHOLD=0.70`).
- **Safety Guardrails & Human Handover**: Enforces `Opt-Out > Sensitive Cases (Legal/Complaint/Abuse/Human Request) > Conflict / Low Confidence > HOT/WARM/COLD`, automated message caps (`MAX_AUTOMATED_MESSAGES_PER_LEAD=3`), `StatusManager` lifecycle transitions, and `SIMULATION_MODE=true` default delivery.
- **SaaS Operator Console (`frontend/`)**: Responsive React + TypeScript + Vite + Tailwind + Recharts dashboard covering Overview analytics, CRM Leads, Lead Dossiers, Human Review Queue, Activity Logs, Evaluation Reports, and Sanitized Settings.

---

## Technology Stack

- **Backend**: Python 3.11+, FastAPI `0.120.0`, Uvicorn `0.38.0`, Pydantic `2.14.2`, Pydantic Settings `2.16.2`
- **Database & Migrations**: SQLAlchemy `2.0.30`, Alembic `1.13.1`, SQLite (default) / PostgreSQL-compatible (`psycopg2-binary`)
- **AI & Reliability**: Official Google Gen AI SDK (`google-genai==3.11.1`, Interactions API), Tenacity `8.3.0`
- **Evaluation**: Scikit-learn `1.4.2`, Matplotlib `3.11.2`
- **Frontend**: React `18.3`, TypeScript `5.7`, Vite `6.2`, Tailwind CSS `4.0`, Recharts `2.15`, Lucide React
- **Quality & Testing**: Pytest `8.4.2`, HTTPX `0.27.0`, Ruff

---

## Architecture & Core Workflow

`Capture (Webhooks) → Normalize & Deduplicate (CRM) → Qualify (Gemini + Evidence Check) → Score (lead_scoring_v1) → Act (Routing / Simulated Outreach / Human Review)`

```mermaid
flowchart LR
    Sources["Instagram / Website Webhooks"] --> Capture["FastAPI + Normalization"]
    Capture --> Dedup["Idempotency & Deduplication"]
    Dedup --> CRM[("CRM Database (8 Models)")]
    CRM --> Qual["Gemini Qualification Agent\n+ Pydantic + Evidence Check"]
    Qual --> Score["Deterministic Scoring Engine\n(lead_scoring_v1)"]
    Score --> Guard["Confidence & Guardrails\n(Opt-out / Risk / Threshold)"]
    Guard -->|HOT| Hot["Consultation Invite (Simulated)"]
    Guard -->|WARM| Warm["Clarification Follow-up (Simulated)"]
    Guard -->|COLD| Cold["Park / Nurture"]
    Guard -->|Risk / Low Conf.| Review["Human Handover Queue"]
    Guard -->|Opt-Out| Suppress["Communication Suppressed"]
```

For full failure, timeout, retry, opt-out, conflict, and lifecycle sequence diagrams, see [docs/architecture.md](docs/architecture.md).

---

## Screenshots & Visual Artifacts

### LeadFlow AI Operator Console (Verified Against Local Backend)

| Lead Detail — Scoring Signals & Separated Confidence | Platform Settings & Guardrail Status |
| :---: | :---: |
| ![Lead Detail Scoring](docs/screenshots/lead-detail-scoring.png) | ![Settings View](docs/screenshots/settings.png) |

### Evaluation Confusion Matrices (`MOCK` Run)

| Prompt V1 Event Confusion Matrix (`n=36`) | Prompt V2 Event Confusion Matrix (`n=36`) |
| :---: | :---: |
| ![V1 Confusion Matrix](evaluation/reports/v1/confusion_matrix.png) | ![V2 Confusion Matrix](evaluation/reports/v2/confusion_matrix.png) |

---

## Database Schema

LeadFlow AI persists all state across eight Alembic-managed tables documented in [docs/database-design.md](docs/database-design.md):
- `leads` — Canonical customer identity, contacts, primary source, and lifecycle status
- `webhook_events` — Raw inbound channel events with `(source, external_event_id)` unique constraint
- `qualifications` — Immutable versioned AI extraction snapshots (`model_name`, `prompt_version`, `evidence`)
- `lead_scores` — Immutable `lead_scoring_v1` numeric scores, categories, signals, and confidence factors
- `activities` — Chronological system-wide audit logs
- `outbound_messages` — Simulated outreach drafts protected by unique `action_key` idempotency
- `human_handoffs` — Escalation queue with reviewer attribution and resolution notes
- `failed_events` — Retryable failure audit trail

---

## AI Qualification, Scoring Rubric & Guardrails

- **Qualification Design** ([docs/qualification-agent.md](docs/qualification-agent.md)): Uses versioned prompts ([prompts/qualification/v1/](prompts/qualification/v1/) and [prompts/qualification/v2/](prompts/qualification/v2/)) with untrusted customer message isolation (`<<<UNTRUSTED_CUSTOMER_MESSAGE>>>`), deterministic risk regex guardrails (`app/core/guardrails.py`), verbatim evidence checks, and bounded clarification questions (`<= 2`).
- **Scoring Rubric (`lead_scoring_v1`)** ([docs/scoring-rubric.md](docs/scoring-rubric.md)):
  - **Weights**: Budget Readiness (`30`) + Timeline Urgency (`25`) + Requirement Clarity (`20`) + Decision Authority (`15`) + Purchase Intent (`10`) = `100`.
  - **Thresholds**: **HOT** (`75–100`), **WARM** (`40–74`), **COLD** (`0–39`). *(Initial baseline assumptions; no invented commercial price ranges.)*
  - **Confidence Policy**: Explicit low-intent / out-of-scope Cold enquiries backed by verified evidence retain `>= 0.70` classification confidence, whereas ambiguous/conflicting/unverified cases drop below `0.70` and route safely to `HumanHandoff`.

---

## Evaluation Results (`MOCK` Full Suite + `LIVE` Gemini Sample)

### 1. Controlled Live Gemini Verification (`gemini-3.5-flash-lite`, 8 Representative Cases)

Executed via `python -m evaluation.run_live_smoke` against the real Google Gen AI Interactions API (`evaluation/reports/live_verification.json`) across `L001`, `L008`, `L013`, `L020`, `L025`, `L027`, `L028`, and `L030`:

| Metric | Live Prompt V1 | Live Prompt V2 |
| --- | ---: | ---: |
| Cases Completed | `8 / 8` (`0` errors) | `8 / 8` (`0` errors) |
| Classification Accuracy | 62.50% (`5 / 8`) | **100.00% (`8 / 8`)** |
| Routing Correctness | 62.50% (`5 / 8`) | **100.00% (`8 / 8`)** |
| Verified / Rejected Evidence Quotes | `36` / `0` | `38` / `0` |
| Input / Output Tokens | `7,929` / `6,638` | `12,873` / `6,865` |
| Mean Qualification Latency | `23,639.11 ms` | `44,590.15 ms` |

### 2. Full 38-Case Pipeline Benchmark (`MOCK` Execution)

Executed via `python -m evaluation.run_all --mode mock` across `38` synthetic records (`33` unique leads across 6 categories + `3` cross-channel duplicates + `2` exact webhook replays).

> **Execution Mode Notice (`MOCK`)**: Metrics below reflect deterministic simulated provider execution (`mock-simulated-v1` vs `mock-simulated-v2`) verifying the full 38-case backend pipeline, deduplication, and idempotency.

| Metric | Prompt V1 (Mock) | Prompt V2 (Mock) |
| --- | ---: | ---: |
| Event accuracy (`n=36` non-replay) | 88.89% | 100.00% |
| Canonical-lead accuracy (`n=33` unique) | 87.88% | 100.00% |
| Hot precision (event) | 100.00% | 100.00% |
| Hot recall (event / canonical) | 81.82% / 77.78% | 100.00% / 100.00% |
| Warm recall (event) | 83.33% | 100.00% |
| Cold recall (event) | 100.00% | 100.00% |
| Macro F1 (event / canonical) | 88.73% / 87.39% | 100.00% / 100.00% |
| Field extraction accuracy (`164` fields) | 89.63% | 97.56% |
| Routing correctness (`n=36`) | 91.67% | 100.00% |
| Evidence support accuracy | 100.00% | 100.00% |
| Deduplication / Idempotency | 100.00% / 100.00% | 100.00% / 100.00% |
| Average local latency (`mode=mock`) | 126.07 ms | 112.85 ms |
| Average LLM cost per lead | Unavailable (no mock tokens) | Unavailable (no mock tokens) |

See [docs/evaluation-report.md](docs/evaluation-report.md) and [evaluation/reports/comparison/failure_analysis.md](evaluation/reports/comparison/failure_analysis.md) for detailed breakdowns.

---

## Installation & Environment Setup

### 1. Backend Setup

```bash
# Create & activate virtual environment (Windows PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install Python dependencies
pip install -r requirements.txt

# Copy environment template (never commit .env)
Copy-Item .env.example .env

# Run database migrations
python -m alembic upgrade head
```

### 2. Frontend Setup

```bash
cd frontend
Copy-Item .env.example .env
npm install
```

### 3. Key Environment Variables (`.env.example`)

```env
APP_NAME=LeadFlow AI
APP_ENV=development
DATABASE_URL=sqlite:///./data/leadflow.db
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.5-flash-lite
LLM_API_KEY=
LLM_TIMEOUT_SECONDS=60
QUALIFICATION_PROMPT_VERSION=v1
SCORING_RUBRIC_VERSION=lead_scoring_v1
SCORING_CONFIDENCE_THRESHOLD=0.70
MAX_AUTOMATED_MESSAGES_PER_LEAD=3
SIMULATION_MODE=true
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

---

## Running the Application & Tests

### Start Backend & Frontend

```bash
# Terminal 1 — FastAPI Backend (http://127.0.0.1:8000)
python -m uvicorn app.main:app --reload

# Terminal 2 — React SaaS Frontend (http://127.0.0.1:5173)
npm run dev --prefix frontend
```

- **Swagger UI**: `http://127.0.0.1:8000/docs`
- **ReDoc**: `http://127.0.0.1:8000/redoc`
- **Health / Readiness**: `GET /api/v1/health`, `GET /api/v1/ready`

### Run Backend Tests, Linting & Evaluation

```bash
# Complete isolated backend test suite (76 tests)
python -m pytest -v

# Linter check
python -m ruff check .

# Validate dataset & run full mock evaluation + V1/V2 comparison
python -m evaluation.dataset_validation
python -m evaluation.run_all --mode mock

# Run controlled 8-case live Gemini smoke comparison or full live suite (requires LLM_API_KEY in .env)
python -m evaluation.run_live_smoke
python -m evaluation.run_all --mode live

# Production frontend TypeScript check & Vite bundle
npm run build --prefix frontend
```

---

## Demo Instructions & Assignment Documentation

- **Walkthrough & Demo Payloads**: [docs/demo-script.md](docs/demo-script.md)
- **System Architecture & Diagrams**: [docs/architecture.md](docs/architecture.md)
- **Database Design**: [docs/database-design.md](docs/database-design.md)
- **Lead Ingestion & Deduplication**: [docs/lead-ingestion.md](docs/lead-ingestion.md)
- **Qualification Agent**: [docs/qualification-agent.md](docs/qualification-agent.md)
- **Scoring Rubric (`lead_scoring_v1`)**: [docs/scoring-rubric.md](docs/scoring-rubric.md)
- **Routing, Guardrails & Actions**: [docs/routing-and-actions.md](docs/routing-and-actions.md)
- **Mini PRD**: [docs/mini-prd.md](docs/mini-prd.md)
- **Engineering Reflection**: [docs/reflection.md](docs/reflection.md)
- **Evaluation Framework & Report**: [docs/evaluation-framework.md](docs/evaluation-framework.md), [docs/evaluation-report.md](docs/evaluation-report.md)
- **Frontend Guide**: [frontend/README.md](frontend/README.md)

---

## Limitations

1. **Simulated Outbound Delivery**: `SIMULATION_MODE=true` persists full drafts and `action_key` audit records in `outbound_messages` without connecting to live SMTP, WhatsApp, or Instagram Messaging APIs.
2. **Sample vs. Full Live Gemini Coverage**: Controlled live Gemini verification (`gemini-3.5-flash-lite`) completed on an 8-case representative sample (`evaluation/reports/live_verification.json`), while the 38-case dataset suite was benchmarked in `mock` mode (`python -m evaluation.run_all --mode mock`).
3. **Synchronous SQLite Persistence**: Single-node SQLite is intended for local evaluation and assignment review; production bursts should migrate `DATABASE_URL` to PostgreSQL and introduce async task workers.

---

## Acknowledgment

Portions of code scaffolding, documentation drafting, test structuring, and iterative debugging across Phases 1–6 were assisted by AI coding tools (**Google Antigravity**), with all architectural decisions, deterministic safety rules, verification runs, and final code edits reviewed and validated directly within this repository.
