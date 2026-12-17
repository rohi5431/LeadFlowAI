# LeadFlow AI — System Architecture

## 1. Project Overview

**LeadFlow AI** is an agentic AI Lead Qualification and Automation Platform automating the full inbound lead lifecycle:

`Capture → Qualify → Store → Score → Act`

Inbound enquiries from Instagram webhooks and website contact forms are validated, normalized, deduplicated, qualified using a provider-abstracted Gemini qualification agent (`QualificationAgent`), scored deterministically (`lead_scoring_v1`), checked against guardrails and confidence gates (`SCORING_CONFIDENCE_THRESHOLD`), and routed to simulated outreach or human review—with every state transition and failure audited in SQLAlchemy.

---

## 2. End-to-End Workflow Architecture

```mermaid
flowchart TD
    IG["Instagram Webhook<br/>POST /api/v1/webhooks/instagram"] --> CAP["FastAPI Capture Layer"]
    WEB["Website Form<br/>POST /api/v1/webhooks/website"] --> CAP

    CAP -->|422 Validation Error| ERR_422["Sanitized Error Response"]
    CAP --> NORM["Normalization Engine<br/>NormalizedLead + SHA-256 hash"]
    NORM --> IDEM["Idempotency &amp; Cross-Channel Deduplication"]

    IDEM -->|Repeated event_id| DUP["HTTP 200 Replay Response<br/>No duplicate mutations"]
    IDEM -->|Email/Phone conflict| CONF_409["HTTP 409 Identity Conflict<br/>Audit logged"]
    IDEM -->|DB Error| DB_FAIL["Rollback Transaction<br/>Sanitized HTTP 500/503"]

    IDEM -->|New or matched lead| CRM[("CRM Database<br/>Lead + WebhookEvent")]

    CRM --> CTX["Qualification Context Builder<br/>Precedence: Form &gt; CRM &gt; Message"]
    CTX --> AGENT["Gemini Qualification Agent<br/>google-genai Interactions API"]

    AGENT -->|Timeout / 503| RETRY_NET["Tenacity Bounded Backoff<br/>Fail -&gt; FailedEvent"]
    AGENT -->|Malformed / Invalid JSON| REPAIR["One Schema Repair Attempt"]
    REPAIR -->|Still Invalid| FAIL_REC["Persist FailedEvent +<br/>qualification.failed Activity"]
    REPAIR -->|Valid JSON| VERIFY

    AGENT -->|Structured JSON| PYD["Pydantic V2 Validation<br/>QualificationExtraction"]
    PYD -->|Invalid| REPAIR
    PYD -->|Valid| VERIFY["Evidence Verification &amp;<br/>Deterministic Guardrails"]

    VERIFY --> QDB[("Qualification Persistence<br/>Immutable Snapshot + Confidence")]
    QDB --> SCORE["Deterministic Scoring Engine<br/>lead_scoring_v1 (0-100)"]
    SCORE --> CONF["Confidence &amp; Guardrails<br/>Extraction / Classification / Scoring"]
    CONF --> ROUTE["Deterministic Routing Engine"]

    ROUTE -->|OPT_OUT| OPT["Communication Suppressed<br/>Status: opted_out"]
    ROUTE -->|RISK / LOW_CONF / CONFLICT| HAND["Human Handover Queue<br/>HumanHandoff (pending)"]
    ROUTE -->|HOT &gt;= 75| HOT["Consultation Invitation<br/>Simulated OutboundMessage"]
    ROUTE -->|WARM 40-74| WARM["Personalized Follow-up<br/>1 Missing-Info Question"]
    ROUTE -->|COLD 0-39| COLD["Park / Low-Touch Nurture<br/>Status: parked"]

    HOT -->|Action / Limit / DB Error| ACT_FAIL["Safe Suppression or<br/>Rollback + FailedEvent"]
    WARM -->|Action / Limit / DB Error| ACT_FAIL

    OPT --> AUDIT[("Audit Logs &amp; Activity History<br/>activities + outbound_messages")]
    HAND --> AUDIT
    HOT --> AUDIT
    WARM --> AUDIT
    COLD --> AUDIT
    DUP --> AUDIT
    FAIL_REC --> AUDIT
```

---

## 3. Complete Lifecycle of One Lead (Sequence Diagram)

```mermaid
sequenceDiagram
    actor Customer
    participant API as FastAPI Router
    participant Ingest as LeadIngestionService
    participant DB as SQLite / PostgreSQL
    participant Qual as QualificationAgent
    participant Gemini as GeminiProvider
    participant Score as LeadScoringEngine
    participant Route as RoutingEngine &amp; Orchestrator

    Customer->>API: POST /api/v1/webhooks/website (payload)
    API->>Ingest: Validate &amp; normalize payload
    Ingest->>DB: Check (source, external_event_id) &amp; deduplicate Lead
    DB-->>Ingest: Lead + WebhookEvent persisted (or 200 duplicate / 409 conflict)
    Ingest-->>API: 201 Created (lead_id)

    Customer->>API: POST /api/v1/leads/{lead_id}/qualify
    API->>Qual: Build QualificationContext (Form &gt; CRM &gt; Message)
    Qual->>Gemini: interactions.create(schema=QualificationExtraction)
    alt Transient error / timeout
        Gemini--xQual: ProviderTimeoutError / ServiceUnavailable
        Qual-->>API: 503 + FailedEvent + qualification.failed Activity
    else Malformed output
        Gemini-->>Qual: Invalid JSON
        Qual->>Gemini: Single schema repair call
    end
    Gemini-->>Qual: Validated JSON + usage/latency telemetry
    Qual->>Qual: Verify verbatim evidence + deterministic risk flags + heuristic confidence
    Qual->>DB: Persist immutable Qualification + activities
    Qual-->>API: 200 OK (qualification_id)

    Customer->>API: POST /api/v1/leads/{lead_id}/process
    API->>Score: Calculate 5 weighted signals (lead_scoring_v1)
    Score->>Score: Separate scoring &amp; classification confidence
    Score->>DB: Persist LeadScore + scoring.completed Activity
    API->>Route: Evaluate Opt-Out &gt; Sensitive Risk &gt; Conflict &gt; Confidence &gt; Tier
    alt Sensitive risk / low confidence / message limit reached
        Route->>DB: Create HumanHandoff + transition Lead -&gt; handed_over
    else Opt-out requested
        Route->>DB: Suppress outbound + transition Lead -&gt; opted_out
    else Eligible HOT / WARM / COLD
        Route->>DB: Render template + persist simulated OutboundMessage (action_key)
    end
    Route-->>API: 200 OK (score, decision, simulated action result)
```

---

## 4. Backend Layer Responsibilities

| Module / Package | Responsibility |
| --- | --- |
| `app/main.py` | FastAPI factory, lifespan validation/DB init, CORS middleware, root metadata, centralized exception handlers. |
| `app/api/router.py` & `app/api/routes/` | Versioned `/api/v1` endpoints (`health`, `webhooks`, `leads`, `qualifications`, `scoring`, `actions`, `review`, `dashboard`, `evaluation`). Thin HTTP adapters only. |
| `app/services/` | Transactional domain workflows: `normalization`, `lead_ingestion`, `lead_query`, `qualification_service`, `lead_scoring`, `routing`, `action_orchestrator`, `handoff_service`, `status_manager`, `dashboard_service`. |
| `app/agents/` | `QualificationContextBuilder`, `QualificationAgent`, `extraction_parser`, `confidence`, `clarification`. |
| `app/scoring/` | Deterministic `ScoringRubric` (`lead_scoring_v1`), `LeadScoringEngine`, `assess_scoring_confidence`, and `build_score_explanation`. |
| `app/actions/` | Follow-up template loader, safe placeholder rendering, and default `SIMULATION_MODE` delivery persistence. |
| `app/core/` | Pydantic Settings (`config.py`), logging (`logging.py`), deterministic guardrails & PII masking (`guardrails.py`), sanitized error handlers (`exceptions.py`). |
| `app/database/` | SQLAlchemy 2.0 `Base`, `UTCDateTime`, `SessionLocal`, SQLite FK enforcement, and 8 core ORM models migrated via Alembic (`migrations/`). |

---

## 5. Configuration, Security & Error Handling

- **Configuration (`app/core/config.py`)**: Validated via Pydantic Settings with `.env` / environment overrides (`DATABASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `SCORING_CONFIDENCE_THRESHOLD`, `MAX_AUTOMATED_MESSAGES_PER_LEAD`, `CORS_ORIGINS`, token pricing variables).
- **Zero PII / Secret Exposure**: `LLM_API_KEY` uses `SecretStr`, email/phone values are masked in structured logs, and unhandled `SQLAlchemyError` / `Exception` responses are sanitized by `register_exception_handlers` (`{"error": {"code", "message"}}`).
