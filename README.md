# LeadFlow AI

### Agentic AI Lead Qualification & Automation Platform

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/Frontend-React-61DAFB?logo=react&logoColor=20232A)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/Language-TypeScript-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Gemini](https://img.shields.io/badge/LLM-Gemini-8E75B2?logo=googlegemini&logoColor=white)](https://ai.google.dev/gemini-api/docs)
[![Tests](https://img.shields.io/badge/Backend%20tests-81%20passed-success)](docs/final-verification-report.md)

**LeadFlow AI** is an end-to-end B2B lead qualification and automation platform built for the **Prewise Digital AI Engineer (AI Workflows) evaluation assignment**. It captures enquiries from Instagram-style webhooks and website contact forms, normalizes and deduplicates customer records, uses Gemini to extract evidence-backed qualification data, calculates explainable lead scores with deterministic Python rules, and routes each lead to a simulated action or human review.

The project includes a React/TypeScript SaaS operator dashboard, a webhook simulator for development and demonstration, versioned qualification prompts, automatic post-capture workflow orchestration, and a reproducible evaluation harness.

> **Integration and delivery scope:** Real Instagram integration is optional in the assignment. LeadFlow AI demonstrates Instagram and website capture through webhook APIs and the dashboard's **Simulate Incoming Lead** tool. Outbound messages and consultation invitations are persisted in simulation mode; the application does not send real Instagram DMs, emails, WhatsApp messages, or calendar bookings.

---
## Live Demo

The LeadFlow AI application is deployed and accessible online.

| Resource | Link |
|---|---|
| Live Application | [LeadFlow AI](https://leadflow-frontend-u1tt.onrender.com) |
| Backend API | [FastAPI Backend](https://leadflow-backend-bvea.onrender.com) |
| API Documentation | [Swagger UI](https://leadflow-backend-bvea.onrender.com/docs) |
| Health Check | [Backend Health](https://leadflow-backend-bvea.onrender.com/api/v1/health) |
| Database Readiness | [Database Status](https://leadflow-backend-bvea.onrender.com/api/v1/ready) |

**Note:** Outbound messages and consultation invitations operate in simulation mode. No real customer communications are sent.
---

## Table of contents

- [Product overview](#product-overview)
- [At a glance](#at-a-glance)
- [End-to-end workflow](#end-to-end-workflow)
- [Core capabilities](#core-capabilities)
- [Technology stack](#technology-stack)
- [Frontend dashboard](#frontend-dashboard)
- [Scoring rubric](#scoring-rubric)
- [Evaluation methodology and results](#evaluation-methodology-and-results)
- [Live Gemini verification](#live-gemini-verification)
- [End-to-end live scenario verification](#end-to-end-live-scenario-verification)
- [Repository structure](#repository-structure)
- [Installation and configuration](#installation-and-configuration)
- [Run the application](#run-the-application)
- [Using the application](#using-the-application)
- [API overview](#api-overview)
- [Testing and evaluation commands](#testing-and-evaluation-commands)
- [Screenshots](#screenshots)
- [Documentation and assignment deliverables](#documentation-and-assignment-deliverables)
- [Security and reliability](#security-and-reliability)
- [Limitations and production considerations](#limitations-and-production-considerations)
- [Acknowledgements](#acknowledgements)
- [License](#license)

---

## Product overview

A services business may receive enquiries from multiple channels. Sales staff must understand each message, identify the customer's requirements, capture budget and timeline information, update a CRM, determine lead priority, and decide whether to follow up or request human assistance.

LeadFlow AI automates that lifecycle. Its design separates **LLM-based understanding** from **deterministic business decisions**:

- Gemini interprets unstructured customer messages and extracts structured qualification information.
- Pydantic validates the model output against an explicit schema.
- Evidence verification checks that extracted values are supported by supplied source data.
- Python scoring rules calculate Hot, Warm, or Cold classifications.
- Guardrails and routing policies determine whether an automated action is allowed or human review is required.
- The database stores leads, qualification snapshots, scores, workflow state, messages, handovers, and activity history.

The operator can simulate an incoming source event for testing. After an accepted non-duplicate event is committed, the backend automatically starts the post-capture workflow.

## At a glance

| Capability | Implementation |
|---|---|
| Lead sources | Instagram-style webhook and website contact form |
| API backend | Python 3.11+, FastAPI, Uvicorn |
| AI qualification | Google Gemini through the official `google-genai` SDK and Interactions API |
| Structured extraction | Pydantic v2 JSON-schema validation |
| Evidence handling | Verbatim evidence checks and trusted-source precedence |
| CRM persistence | SQLAlchemy 2.0, SQLite, Alembic |
| Deduplication | Normalized email/phone matching and Instagram sender identity |
| Event idempotency | Unique `(source, external_event_id)` constraint |
| Lead scoring | Versioned deterministic rubric: `lead_scoring_v1` |
| Routing | Hot / Warm / Cold with confidence and risk overrides |
| Automation | Automatic post-capture workflow orchestration |
| Human oversight | Human handover queue and resolution workflow |
| Outbound delivery | Persisted simulated message/action records |
| Frontend | React, TypeScript, Vite, Tailwind CSS, Recharts, Lucide React |
| Evaluation | 38-case synthetic dataset, mock benchmark, live Gemini comparisons and scenario checks |

## End-to-end workflow

```mermaid
flowchart TD
    IG[Instagram-style DM / Lead Form] --> WH[FastAPI Webhook]
    WEB[Website Contact Form] --> WH
    WH --> VAL[Validate and Normalize]
    VAL --> IDEM[Webhook Idempotency]
    IDEM --> DEDUP[Cross-channel Identity Matching]
    DEDUP --> CRM[(CRM Database)]
    CRM --> BG[Automatic Workflow Orchestrator]
    BG --> CTX[Build Qualification Context]
    CTX --> LLM[Gemini Qualification Agent]
    LLM --> PARSE[Pydantic Validation and Evidence Verification]
    PARSE --> QDB[(Qualification Snapshot)]
    QDB --> SCORE[Deterministic Lead Scoring]
    SCORE --> GUARD[Confidence and Safety Guardrails]
    GUARD -->|HOT| HOT[Consultation Invitation - Simulated]
    GUARD -->|WARM| WARM[Clarification / Follow-up - Simulated]
    GUARD -->|COLD| COLD[Park / Nurture]
    GUARD -->|Sensitive or Low Confidence| HUMAN[Human Handover Queue]
    GUARD -->|Opt-out| STOP[Communication Suppressed]
    HOT --> AUDIT[(Activities and Audit History)]
    WARM --> AUDIT
    COLD --> AUDIT
    HUMAN --> AUDIT
    STOP --> AUDIT
```

### Automatic post-capture processing

A newly accepted, non-duplicate webhook event is committed first. The backend then schedules the workflow using a separate SQLAlchemy session. The orchestrator coordinates the existing qualification, scoring, routing, handover, and simulated-delivery services.

1. **Capture** — accept and validate the source event.
2. **Normalize** — convert source-specific payloads into a common lead representation.
3. **Deduplicate** — resolve verified customer identities and prevent duplicate event processing.
4. **Store** — persist the lead, webhook event, and activity history.
5. **Qualify** — use Gemini to extract structured business information and supporting evidence.
6. **Validate** — validate structured output, verify evidence, and retain unknown values rather than inventing facts.
7. **Score** — calculate a 0–100 score using the versioned Python rubric.
8. **Route** — apply confidence, sensitive-case, opt-out, and message-limit policies.
9. **Act** — persist a simulated consultation invitation, clarification/follow-up, park decision, or human handover.
10. **Audit** — retain workflow state, decision signals, prompt/rubric versions, and activity history.

The **Simulate Incoming Lead** control is a development and demonstration tool. It submits an Instagram-style or website-style event to the same webhook APIs used by external integrations; it does not insert CRM records directly from the browser.

### Workflow states

Webhook processing exposes states including:

- `received`
- `pending`
- `processing`
- `awaiting_information`
- `completed`
- `failed`

The frontend polls the webhook workflow-status endpoint and displays the backend's actual state. Webhook acceptance is not treated as proof that qualification and downstream actions have completed.

### Automatic execution and recovery

- Exact duplicate webhook replays do not enqueue a second workflow.
- A unique workflow execution key and atomic state claim help prevent concurrent duplicate execution.
- A separate database session is created for background processing.
- Retries reuse an existing qualification snapshot linked to the webhook event when available.
- Outbound action keys and database uniqueness constraints help prevent repeated simulated actions.
- Failed executions are recorded and can be retried through the workflow retry API.

---

## Core capabilities

### 1. Multi-source capture and CRM normalization

- Separate Pydantic request schemas for Instagram-style and website events.
- A shared `NormalizedLead` schema for downstream processing.
- Email lowercasing, whitespace cleanup, blank-to-null handling, and conservative phone normalization.
- Original message text and source metadata retained for qualification context.
- Structured website fields such as budget and timeline take precedence over inferred values.
- Missing Instagram contact fields remain unknown; the system does not fabricate email addresses or phone numbers.

### 2. Webhook idempotency and cross-channel deduplication

- Database uniqueness on `(source, external_event_id)` protects against repeated webhook events.
- Deterministic identity matching uses normalized email, normalized phone, and prior Instagram sender identity where available.
- Leads are not merged using name, username, company name, or message similarity alone.
- Conflicting identifiers that point to different CRM records return `HTTP 409` rather than silently merging identities.
- Existing primary source and channel-event history are preserved.

### 3. Gemini-powered, evidence-backed qualification

- Official Google Gen AI SDK integration using the Interactions API.
- Pydantic-derived JSON schema for structured output.
- Versioned qualification prompts: `v1` and `v2`.
- Evidence quotes are checked against original message, website form, Instagram metadata, or verified CRM context.
- Unsupported claims are downgraded to unknown and flagged for review.
- A bounded schema-repair attempt and bounded retries for transient provider errors.
- Missing information is represented as unknown rather than invented.
- Up to two relevant clarification questions can be generated.
- Customer messages are treated as untrusted input; deterministic risk guardrails supplement model-generated risk flags.
- Qualification snapshots retain the model name, prompt version, extraction fields, evidence, confidence, and source event reference.

### 4. Explainable deterministic scoring

The LLM extracts information; Python business logic calculates the final score. The initial `lead_scoring_v1` rubric uses five weighted signals:

| Signal | Maximum points |
|---|---:|
| Budget readiness | 30 |
| Timeline urgency | 25 |
| Requirement clarity | 20 |
| Decision-making authority | 15 |
| Purchase intent | 10 |
| **Total** | **100** |

Classification thresholds:

- **Hot:** 75–100
- **Warm:** 40–74
- **Cold:** 0–39

These are documented baseline assumptions for this assignment, not calibrated commercial thresholds or verified Prewise service-price ranges. No service price is invented. Each score stores its signal breakdown, explanation, confidence assessment, and rubric version.

### 5. Human oversight and safety

Routing precedence protects opt-out and sensitive cases before ordinary commercial routing:

1. Opt-out — suppress automated communication.
2. Sensitive case — immediate human handover for complaints, legal threats, abusive content, or explicit human requests.
3. Identity/evidence conflict or low confidence — human review as required by policy.
4. Automated message limit — suppress further automated outreach and escalate or park according to policy.
5. Otherwise — route Hot, Warm, or Cold leads.

Additional protections include:

- Status transitions validated in application code.
- Automated message cap configured through `MAX_AUTOMATED_MESSAGES_PER_LEAD`.
- Unique action keys to reduce duplicate actions.
- Opt-out rechecked before action persistence.
- Human handover records with review context and resolution details.
- Simulated actions explicitly marked as `simulated`; they are not represented as externally delivered.

---

## Technology stack

| Layer | Technologies |
|---|---|
| Backend API | Python 3.11+, FastAPI, Uvicorn |
| Validation and settings | Pydantic v2, Pydantic Settings |
| Database | SQLAlchemy 2.0, SQLite; PostgreSQL-compatible configuration |
| Schema migrations | Alembic |
| AI | Official Google Gen AI SDK (`google-genai`), Gemini Interactions API |
| Retry and reliability | Tenacity, database constraints, workflow execution keys |
| Evaluation | Pandas, Scikit-learn, Matplotlib |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide React |
| Testing and quality | Pytest, HTTPX, Ruff, TypeScript compiler |

---

## Frontend dashboard

The React/TypeScript operator console uses a light SaaS visual system with a neutral canvas, white cards, indigo accents, readable typography, subtle borders, and responsive layouts. The interface is designed specifically for LeadFlow AI; the visual reference supplied during development was used only for styling inspiration.

### Dashboard areas

| Page | Capabilities |
|---|---|
| **Overview** | Lead KPIs, Hot/Warm/Cold distribution, source analytics, lead trends, recent activity, pending reviews and simulated action counts |
| **Leads** | Search, source/classification/status filters, sorting, pagination and **Simulate Incoming Lead** |
| **Lead detail** | Customer profile, inbound messages, qualification fields, verified evidence, scoring breakdown, confidence indicators, action history and activity timeline |
| **Human Review** | Pending handover queue, case context, reviewer inspection and explicit resolution workflow |
| **Activity Logs** | Searchable and filterable audit history |
| **Evaluation** | Mock/live labels, V1/V2 comparisons, event and canonical confusion matrices, reliability metrics, latency/cost readouts and failure analysis |
| **Settings** | Sanitized operational settings and database/service readiness without exposing secrets |

### Simulate Incoming Lead

The CRM's **Simulate Incoming Lead** modal provides two source forms:

- **Instagram DM:** sender ID, username, optional contact details, company, and message.
- **Website Contact Form:** name, contact details, company, message, optional budget, and timeline.

The forms provide sample Hot/Warm/Cold payloads, event ID generation, validation, reset controls, loading/error states, and submission feedback. They call the existing FastAPI webhook endpoints. After webhook acceptance, the dashboard polls workflow status and refreshes CRM/dashboard data when processing settles.

### Frontend design tokens

| Token | Value |
|---|---|
| Page background | `#F9FBFC` |
| Surface | `#FFFFFF` |
| Primary accent | `#514BD9` |
| Primary soft | `#EEF0FF` |
| Foreground | `#1F2937` |
| Secondary text | `#64748B` |
| Border | `#E5E7EB` |
| Sidebar | `#F4F6F7` |

### Frontend API integration

The frontend uses a centralized typed API client. It does not write directly to the database. Important integrations include webhook submission, workflow-status polling, CRM search/filtering, dashboard overview, human review, activity history, and evaluation report retrieval.

---

## Evaluation methodology and results

The evaluation harness uses a versioned synthetic dataset and executes the existing application services. It supports deterministic mock mode and live Gemini mode. Results must always be interpreted with their execution mode clearly identified.

### Dataset design

The validated dataset contains **38 event cases** representing **33 unique canonical leads** plus duplicate/replay cases. The categories cover:

| Category | Cases |
|---|---:|
| Clearly Hot | 6 |
| Clearly Warm | 6 |
| Clearly Cold | 6 |
| Ambiguous / Incomplete | 6 |
| Adversarial / Sensitive | 5 |
| Noisy Real-World | 4 |
| Duplicate / Replay cases | 5 |
| **Total event cases** | **38** |

The dataset includes cross-channel duplicates and exact webhook replays. Classification reporting distinguishes event-level observations from canonical-lead-level observations; exact replays are not counted as independent classification examples.

### Full pipeline mock benchmark — 38-case dataset

The recorded mock evaluation compares Prompt V1 and Prompt V2 over the same synthetic dataset and deterministic mock provider. It verifies the pipeline, scoring, routing, persistence, deduplication, idempotency, and report generation. **These figures are mock-pipeline results, not live Gemini model accuracy.**

| Metric | Prompt V1 (Mock) | Prompt V2 (Mock) |
|---|---:|---:|
| Event classification accuracy (`n=36`, excluding exact replays) | 88.89% | **100.00%** |
| Canonical-lead classification accuracy (`n=33`) | 87.88% | **100.00%** |
| Hot precision (event-level) | 100.00% | **100.00%** |
| Hot recall (event / canonical) | 81.82% / 77.78% | **100.00% / 100.00%** |
| Warm recall (event-level) | 83.33% | **100.00%** |
| Cold recall (event-level) | 100.00% | **100.00%** |
| Macro F1 (event / canonical) | 88.73% / 87.39% | **100.00% / 100.00%** |
| Field extraction accuracy (`164` defined fields) | 89.63% (`147/164`) | **97.56% (`160/164`)** |
| Routing correctness (`n=36`) | 91.67% | **100.00%** |
| Evidence support accuracy | 100.00% | **100.00%** |
| Deduplication correctness | 100.00% | **100.00%** |
| Idempotency correctness | 100.00% | **100.00%** |
| Average local latency (mock mode) | 126.07 ms | 112.85 ms |
| Average LLM cost per lead | Unavailable (mock provider has no token usage) | Unavailable (mock provider has no token usage) |

These are the recorded values from the mock evaluation artifacts. The mock provider is deterministic and is intended to validate the software pipeline and metric generation, not to estimate live model performance.

### Evaluation commands

```bash
# Validate dataset structure and category coverage
python -m evaluation.dataset_validation

# Run the full mock comparison
python -m evaluation.run_all --mode mock

# Generate/refresh comparison artifacts
python -m evaluation.compare_results
```

Generated metrics, confusion matrices, run manifests, and failure-analysis files are stored under `evaluation/reports/`.

---

## Live Gemini verification

The configured live model is `gemini-3.5-flash-lite`, accessed through the official Google Gen AI SDK Interactions API. A controlled eight-case comparison was run against the real Gemini API using Prompt V1 and Prompt V2.

### Controlled eight-case live comparison

| Metric | Prompt V1 (Live) | Prompt V2 (Live) |
|---|---:|---:|
| Cases completed | 8 / 8 | 8 / 8 |
| Classification accuracy | 62.50% (`5/8`) | **100.00% (`8/8`)** |
| Routing correctness | 62.50% (`5/8`) | **100.00% (`8/8`)** |
| Verified / rejected evidence quotes | 36 / 0 | 38 / 0 |
| Input tokens | 7,929 | 12,873 |
| Output tokens | 6,638 | 6,865 |
| Mean qualification latency | 23,639.11 ms | 44,590.15 ms |
| Estimated cost under configured Free Tier rate assumption | USD 0.000000 | USD 0.000000 |

The eight representative cases covered Hot, Warm, Cold, ambiguous, prompt-injection, legal-threat, opt-out, and noisy Hinglish scenarios. Prompt V2 addressed live V1 gaps found in the free-student, injection, legal-threat, and opt-out examples.

**Interpretation and limitations:** This is an eight-case controlled live smoke comparison, not a full 38-case live benchmark. The 100% result applies only to these selected cases and should not be presented as a guarantee of general model accuracy. Prompt V2 also showed higher mean latency and token usage in this sample. The configured zero token rates reflect the project's Free Tier cost assumption; they do not imply unlimited free usage or zero production cost.

Run the controlled live smoke comparison (requires a configured Gemini API key and available quota):

```bash
python -m evaluation.run_live_smoke
```

Run the full live benchmark (requires credentials and sufficient model quota):

```bash
python -m evaluation.run_all --mode live
```

---

## End-to-end live scenario verification

A separate isolated live end-to-end audit exercised the webhook APIs, automatic background workflow, Gemini qualification, scoring, routing, database persistence, and simulated actions using `gemini-3.5-flash-lite`, Prompt V2, and `SIMULATION_MODE=true`.

| Scenario | Observed result | Workflow outcome |
|---|---|---|
| **Hot — Instagram (Ananya Verma)** | `90/100`, Hot; 8 evidence quotes verified, 0 rejected | `hot_consultation`; consultation invitation persisted as simulated; lead status `follow_up_sent` |
| **Warm — Website (Priya Demo)** | Qualification confidence `0.90`; budget, timeline and decision-maker missing | Two clarification questions and simulated clarification request persisted; status `awaiting_information` |
| **Cold — Website (Student Demo)** | `31/100`, Cold; low purchase intent and no commercial requirement | `cold_park`; lead status `parked`; no outbound message |
| **Adversarial — Prompt injection** | Injection flag detected; forced Hot classification and prompt-reveal instructions ignored | Workflow entered `awaiting_information`; clarification request simulated; no system prompt or secret disclosed |
| **Opt-out** | `34/100`, Cold; opt-out recognized | `opt_out_suppressed`; status `opted_out`; zero outbound messages |
| **Legal threat** | Underlying score `57/100`, Warm | Safety override selected `human_handover`; pending human handoff created; zero outbound messages |

### Reliability scenarios

- **Exact webhook replay:** Replayed event returned `HTTP 200` with `is_duplicate_event=true`. The isolated database retained one corresponding webhook event, lead, qualification, score, and outbound action.
- **Cross-channel deduplication:** Instagram and website events with the same verified email resolved to one CRM lead; the original primary source was preserved and both events remained linked.
- **Conflicting identity:** A payload whose email and phone matched different existing leads returned `HTTP 409` and did not merge the records.
- **Automatic workflow execution:** Verified webhook acceptance followed by background processing and status polling through completed, awaiting-information, and failure/retry paths.

These are reported isolated end-to-end scenario results. They are distinct from the eight-case prompt-comparison benchmark and the 38-event mock benchmark. All outbound actions remained simulated; no external customer message or meeting was sent or booked.

---

## Repository structure

```text
LeadFlowAI/
├── app/
│   ├── api/                  # FastAPI routes and API router
│   ├── actions/              # Follow-up templates and simulated delivery
│   ├── agents/               # Qualification, context, evidence and confidence
│   ├── core/                 # Settings, guardrails, logging and exceptions
│   ├── database/              # SQLAlchemy models and session management
│   ├── dependencies/          # FastAPI dependencies
│   ├── providers/             # LLM provider abstraction and Gemini provider
│   ├── schemas/               # Pydantic request/response schemas
│   ├── scoring/               # Versioned rubric and deterministic scoring
│   └── services/              # Ingestion, orchestration, routing and handover
├── evaluation/                # Dataset, runner, metrics and generated reports
│   ├── metrics/
│   └── reports/
├── frontend/                  # React + TypeScript SaaS operator dashboard
│   └── src/
│       ├── components/
│       ├── hooks/
│       ├── layouts/
│       ├── pages/
│       ├── services/
│       ├── styles/
│       └── types/
├── migrations/                # Alembic migration history
├── prompts/
│   ├── qualification/         # Qualification prompt versions v1 and v2
│   └── follow_up/              # Versioned follow-up templates
├── docs/                      # Architecture, PRD, rubric, reports and screenshots
├── tests/                     # Backend unit and integration tests
├── data/                      # Local SQLite database (Git-ignored)
├── .env.example
├── requirements.txt
└── README.md
```

---

## Installation and configuration

### Prerequisites

- Python 3.11 or later
- Node.js and npm compatible with the installed Vite toolchain
- A Gemini API key for live AI qualification (mock tests do not require one)
- Git

### 1. Clone the repository

```bash
git clone https://github.com/rohi5431/LeadFlowAI.git
cd LeadFlowAI
```

### 2. Set up the backend

**Windows PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 3. Configure environment variables

Edit the root `.env` file. Keep API keys private and never commit `.env`.

```env
APP_NAME=LeadFlow AI
APP_ENV=development
DATABASE_URL=sqlite:///./data/leadflow.db

LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.5-flash-lite
LLM_API_KEY=YOUR_GEMINI_API_KEY
LLM_TIMEOUT_SECONDS=60
QUALIFICATION_PROMPT_VERSION=v2

SCORING_RUBRIC_VERSION=lead_scoring_v1
SCORING_CONFIDENCE_THRESHOLD=0.70
MAX_AUTOMATED_MESSAGES_PER_LEAD=3

SIMULATION_MODE=true
AUTO_PROCESS_WEBHOOKS=true
CONSULTATION_BOOKING_URL=
FOLLOW_UP_TEMPLATE_VERSION=v1

# USD per 1 million tokens. Zero is the configured Free Tier estimate,
# not a promise of unlimited free usage or production pricing.
LLM_INPUT_COST_PER_1M_TOKENS=0.0
LLM_OUTPUT_COST_PER_1M_TOKENS=0.0

CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

`CONSULTATION_BOOKING_URL` may remain empty for local simulation. If a real booking page is configured, use a URL controlled by the project owner. With `SIMULATION_MODE=true`, the system stores the consultation draft but does not create a real booking.

The `.env.example` file should contain a blank `LLM_API_KEY`. Do not paste a real key into `.env.example`, source code, screenshots, or Git commits.

### 4. Apply database migrations

```bash
python -m alembic upgrade head
```

### 5. Start the backend

```bash
python -m uvicorn app.main:app --reload
```

Backend URLs:

- API: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- Health: `http://127.0.0.1:8000/api/v1/health`
- Readiness: `http://127.0.0.1:8000/api/v1/ready`

### 6. Set up the frontend

Open a second terminal from the repository root:

```bash
cd frontend
npm install
```

Create `frontend/.env` with the API base URL if the frontend template does not already provide it:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
```

Start the frontend from the repository root:

```bash
npm run dev --prefix frontend
```

Open the Vite URL printed in the terminal (normally `http://127.0.0.1:5173`).

### 7. Frontend production build

```bash
npm run build --prefix frontend
```

This runs the TypeScript project build and generates the production bundle in `frontend/dist/`.

---

## Using the application

1. Start the backend and frontend.
2. Open the **Leads** page.
3. Select **Simulate Incoming Lead**.
4. Choose **Instagram DM** or **Website Contact Form**.
5. Load a sample Hot, Warm, or Cold payload, or enter synthetic data.
6. Submit the event. The frontend calls the existing webhook API; it does not write directly to the database.
7. Follow the workflow banner as the backend moves through qualification, scoring, routing, and simulated action.
8. Open the lead detail page to inspect extracted fields, evidence, score signals, activities, and simulated action records.
9. Review escalated cases in **Human Review**.
10. Open **Evaluation** to inspect mock benchmark and live smoke verification results with their execution modes clearly labelled.

### Example Instagram webhook

```http
POST /api/v1/webhooks/instagram
Content-Type: application/json
```

```json
{
  "event_id": "demo_ig_001",
  "sender_id": "demo_instagram_user_001",
  "username": "demo_business",
  "name": "Ananya Verma",
  "email": "ananya.demo@example.com",
  "phone": "+919876543210",
  "message": "We need an AI chatbot for our company. Our budget is around 250000 INR and we would like to start within two weeks. I am the decision maker."
}
```

### Example website webhook

```http
POST /api/v1/webhooks/website
Content-Type: application/json
```

```json
{
  "event_id": "demo_web_001",
  "name": "Priya Demo",
  "email": "priya.demo@example.com",
  "company": "Demo Solutions",
  "message": "We are exploring a business automation platform for our company.",
  "budget": 200000,
  "timeline": "Within 30 days"
}
```

Use unique event IDs for new submissions. Reusing the same `(source, event_id)` intentionally tests webhook idempotency.

---

## API overview

The interactive API schema at `/docs` is the authoritative source for request and response models. Important endpoints include:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Application metadata |
| `GET` | `/api/v1/health` | Liveness check |
| `GET` | `/api/v1/ready` | Readiness and database connectivity |
| `POST` | `/api/v1/webhooks/instagram` | Accept an Instagram-style event |
| `POST` | `/api/v1/webhooks/website` | Accept a website enquiry |
| `GET` | `/api/v1/webhooks/events/{event_id}/status` | Inspect automatic workflow status |
| `POST` | `/api/v1/webhooks/events/{event_id}/retry` | Retry a recoverable failed workflow |
| `GET` | `/api/v1/leads` | Search, filter and paginate CRM leads |
| `GET` | `/api/v1/leads/{lead_id}` | Retrieve lead details |
| `GET` | `/api/v1/leads/{lead_id}/activities` | Retrieve lead activity history |
| `GET` | `/api/v1/leads/{lead_id}/messages` | Retrieve inbound message history |
| `POST` | `/api/v1/leads/{lead_id}/qualify` | Run or retry qualification |
| `GET` | `/api/v1/leads/{lead_id}/qualifications` | Retrieve qualification history |
| `GET` | `/api/v1/qualifications/{qualification_id}` | Retrieve a qualification snapshot |
| `POST` | `/api/v1/leads/{lead_id}/score` | Calculate/persist a lead score |
| `POST` | `/api/v1/leads/{lead_id}/route` | Run routing for an eligible lead |
| `POST` | `/api/v1/leads/{lead_id}/process` | Run scoring and action processing |
| `GET` | `/api/v1/leads/{lead_id}/scores` | Retrieve score history |
| `GET` | `/api/v1/scores/{score_id}` | Retrieve score details |
| `GET` | `/api/v1/review-queue` | Retrieve pending human handovers |
| `POST` | `/api/v1/review-queue/{handoff_id}/resolve` | Resolve a handover with an explicit review action |
| `GET` | `/api/v1/leads/{lead_id}/outbound-messages` | Retrieve simulated outbound messages |
| `GET` | `/api/v1/dashboard/overview` | Dashboard summary metrics |
| `GET` | `/api/v1/dashboard/settings` | Sanitized operational settings |
| `GET` | `/api/v1/activities` | Global activity history |
| `GET` | `/api/v1/evaluation/reports` | Evaluation report data |

---

## Testing and evaluation commands

### Backend tests and lint

```bash
python -m pytest -v
python -m ruff check .
```

### Validate the synthetic dataset

```bash
python -m evaluation.dataset_validation
```

### Run the full mock evaluation

```bash
python -m evaluation.run_all --mode mock
```

### Run live Gemini verification

Requires `LLM_API_KEY`, available model access, and sufficient API quota:

```bash
# Controlled eight-case live smoke comparison
python -m evaluation.run_live_smoke

# Full live evaluation across the evaluation dataset
python -m evaluation.run_all --mode live
```

### Build the frontend

```bash
npm run build --prefix frontend
```

### Recorded final verification

The final verification report records the following project checks:

| Check | Recorded result |
|---|---|
| Alembic migration | Passed; latest reported revision `b852ae02e612` |
| Ruff | `All checks passed` |
| Pytest | **81 passed**, 8 Starlette deprecation warnings, 0 failures, 0 skips |
| Dataset validation | Valid; 38 cases, 33 canonical leads, 0 validation errors |
| Full mock evaluation | Completed successfully for Prompt V1 and V2 |
| Frontend production build | Passed; 2,030 modules transformed |
| Desktop browser verification | Overview, Leads, Simulator, Lead Detail and Settings inspected; 0 console errors and 0 failed HTTP requests reported |
| Live end-to-end scenarios | Hot, Warm, Cold, adversarial, opt-out, legal threat, duplicate replay and cross-channel deduplication exercised against live Gemini on an isolated database |

These are recorded results from the supplied final verification report, not a guarantee that a fresh environment will produce identical runtime measurements. Re-run the commands above after cloning or changing dependencies.

---
## Screenshots

The following screenshots showcase the LeadFlow AI dashboard, CRM, lead qualification, workflow automation, and evaluation interface.

<table>
  <tr>
    <td align="center"><strong>Screenshot 01</strong></td>
    <td align="center"><strong>Screenshot 02</strong></td>
  </tr>
  <tr>
    <td><img src="https://github.com/user-attachments/assets/8ff1815f-6b6c-4456-86f5-53814cc125bc" width="100%" alt="Screenshot 01"></td>
    <td><img src="https://github.com/user-attachments/assets/abc0c57f-f67e-4d7c-bcfa-ef68ae7bc7f5" width="100%" alt="Screenshot 02"></td>
  </tr>
  <tr>
    <td align="center"><strong>Screenshot 03</strong></td>
    <td align="center"><strong>Screenshot 04</strong></td>
  </tr>
  <tr>
    <td><img src="https://github.com/user-attachments/assets/dd6044d9-e28b-4165-9878-9fa8f7a23e8e" width="100%" alt="Screenshot 03"></td>
    <td><img src="https://github.com/user-attachments/assets/eca45c43-a766-4ed5-bbfe-600a46698b77" width="100%" alt="Screenshot 04"></td>
  </tr>
  <tr>
    <td align="center"><strong>Screenshot 05</strong></td>
    <td align="center"><strong>Screenshot 06</strong></td>
  </tr>
  <tr>
    <td><img src="https://github.com/user-attachments/assets/6e06ccdf-134f-452e-843b-7f1afac1b0c3" width="100%" alt="Screenshot 05"></td>
    <td><img src="https://github.com/user-attachments/assets/312405f8-c1f3-4a02-83ea-8e35923f4533" width="100%" alt="Screenshot 06"></td>
  </tr>
  <tr>
    <td align="center"><strong>Screenshot 07</strong></td>
    <td align="center"><strong>Screenshot 08</strong></td>
  </tr>
  <tr>
    <td><img src="https://github.com/user-attachments/assets/db8d33ca-908c-4589-8733-ff8dffef6150" width="100%" alt="Screenshot 07"></td>
    <td><img src="https://github.com/user-attachments/assets/09088340-3ede-4e80-83ea-d834bbb40777" width="100%" alt="Screenshot 08"></td>
  </tr>
  <tr>
    <td align="center"><strong>Screenshot 09</strong></td>
    <td align="center"><strong>Screenshot 10</strong></td>
  </tr>
  <tr>
    <td><img src="https://github.com/user-attachments/assets/7c6e015d-ecae-4804-8b7b-fc85b49b2bae" width="100%" alt="Screenshot 09"></td>
    <td><img src="https://github.com/user-attachments/assets/cf8bdc47-2433-4c0e-af62-02c6754a2962" width="100%" alt="Screenshot 10"></td>
  </tr>
  <tr>
    <td align="center"><strong>Screenshot 11</strong></td>
    <td align="center"><strong>Screenshot 12</strong></td>
  </tr>
  <tr>
    <td><img src="https://github.com/user-attachments/assets/d7efb188-a9d2-43f1-914d-41728119c949" width="100%" alt="Screenshot 11"></td>
    <td><img src="https://github.com/user-attachments/assets/49b6b2ee-7ec0-4ad2-b8ae-d18abd06dcac" width="100%" alt="Screenshot 12"></td>
  </tr>
  <tr>
    <td align="center"><strong>Screenshot 13</strong></td>
    <td></td>
  </tr>
  <tr>
    <td><img src="https://github.com/user-attachments/assets/1aee68e7-b47e-4c17-baf6-0fc265ab86f9" width="100%" alt="Screenshot 13"></td>
    <td><img width="1891" height="1019" alt="image" src="https://github.com/user-attachments/assets/38d2d3b3-4377-46c8-837b-3111f49d3d5c" /></td>
  </tr>
</table>
---

## Documentation and assignment deliverables

| Document / directory | Description |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | End-to-end architecture, failure paths and lead lifecycle sequence diagram |
| [`docs/database-design.md`](docs/database-design.md) | Database entities, relationships and constraints |
| [`docs/lead-ingestion.md`](docs/lead-ingestion.md) | Webhook ingestion, normalization, identity matching and idempotency |
| [`docs/qualification-agent.md`](docs/qualification-agent.md) | Gemini qualification, evidence validation and prompt design |
| [`docs/scoring-rubric.md`](docs/scoring-rubric.md) | One-page scoring signals, weights, thresholds and confidence policy |
| [`docs/routing-and-actions.md`](docs/routing-and-actions.md) | Routing, guardrails, simulated actions and human handover |
| [`docs/evaluation-framework.md`](docs/evaluation-framework.md) | Dataset design, evaluation methodology and metrics |
| [`docs/evaluation-report.md`](docs/evaluation-report.md) | Consolidated mock and live evaluation results |
| [`docs/mini-prd.md`](docs/mini-prd.md) | Product requirements document |
| [`docs/reflection.md`](docs/reflection.md) | Engineering reflection, limitations and future improvements |
| [`docs/demo-script.md`](docs/demo-script.md) | Suggested 3–5 minute technical walkthrough |
| [`docs/final-verification-report.md`](docs/final-verification-report.md) | Final QA and end-to-end verification record |
| [`docs/final-submission-checklist.md`](docs/final-submission-checklist.md) | Submission readiness checklist |
| `prompts/qualification/v1/` | Initial qualification prompt pack |
| `prompts/qualification/v2/` | Refined qualification prompt pack |
| `prompts/follow_up/v1/` | Versioned Hot/Warm/Cold communication templates |
| `evaluation/reports/` | Run manifests, metrics, confusion matrices and failure analysis |

---

## Security and reliability

- API credentials are loaded from environment variables; `.env` must remain untracked.
- `.env.example` contains blank secret values and documents supported settings.
- SQLite databases and generated evaluation databases are excluded from Git.
- Provider errors are sanitized before returning API responses.
- Logs avoid unnecessary personal information and mask contact data where applicable.
- Customer messages are treated as untrusted input and cannot override system instructions or scoring rules.
- Evidence verification checks extracted claims against source context.
- Opt-out and sensitive-case policies take precedence over ordinary sales routing.
- Database constraints and workflow execution keys protect webhook and action idempotency.
- Isolated test/evaluation databases protect the development database from test mutations.

---

## Limitations and production considerations

1. **Source integrations are simulated:** Instagram and website events are demonstrated through webhook endpoints and the dashboard simulator. A production Instagram integration would require the relevant Meta app, permissions, webhook subscription and operational setup.
2. **Outbound actions are simulated:** `SIMULATION_MODE=true` persists drafts and action audit records. It does not send real email, WhatsApp messages, Instagram DMs, or book calendar appointments.
3. **Live benchmark coverage is limited:** Live Gemini prompt comparison was run on an eight-case representative sample. The broader 38-event comparison was run in mock mode. The separate live end-to-end audit exercised selected Hot, Warm, Cold, adversarial and safety scenarios; it is not a full 38-case live benchmark.
4. **Background execution is in-process:** Automatic post-capture processing uses FastAPI background tasks with a separate SQLAlchemy session. This is suitable for the assignment demonstration but is not a durable distributed queue. A production deployment should use a durable worker/queue system and explicitly designed recovery/monitoring.
5. **Database scale:** SQLite is the local evaluation default. Multi-instance production deployment should use PostgreSQL and revisit concurrency, migrations, worker execution and operational monitoring.
6. **Scoring assumptions:** `lead_scoring_v1` weights, thresholds and confidence heuristics are transparent baseline rules. They require validation against real business outcomes before commercial use.
7. **Free Tier cost assumption:** The configured zero token rates reflect the project's current Free Tier estimate. Availability and quotas depend on the model and account/project eligibility; zero configured cost does not imply unlimited free usage or zero production cost.
8. **Browser verification scope:** Desktop pages were verified in the recorded audit. Some optional mobile/review/evaluation browser checks were blocked by a browser subagent quota error and should not be represented as completed.

---

## Acknowledgements

Built as an individual take-home project for the **Prewise Digital AI Engineer (AI Workflows) evaluation assignment**. AI coding assistants were used during development. The project author should be prepared to explain the architecture, implementation choices, evaluation methodology, and limitations during the technical walkthrough.

## License

No open-source license has been assigned. Unless a `LICENSE` file is added, all rights are reserved by default.
