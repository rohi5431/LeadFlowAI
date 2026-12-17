# LeadFlow AI — Database Design (Phase 1)

## 1. Design Principles

- **Portable SQLAlchemy 2.0 Schema**: Built using portable column types (`Integer`, `String`, `Text`, `Numeric`, `Boolean`, `Float`, `JSON`, `DateTime(timezone=True)`) compatible with both **SQLite** (Phase 1 development) and **PostgreSQL** (future production).
- **Consistent UTC Timestamps**: All timestamp columns use `UTCDateTime`, persisting `DateTime(timezone=True)` and normalizing values to UTC on both SQLite and PostgreSQL.
- **Referential Integrity**: Foreign keys are enforced at the database level (including `PRAGMA foreign_keys=ON` on every SQLite connection).
- **Deterministic Constraint Naming**: `Base.metadata` uses a uniform naming convention (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`) to guarantee clean Alembic migrations.
- **Idempotency & Auditability**: Database-level unique constraints prevent duplicate webhook ingestion and duplicate outbound message dispatch.
- **PII Protection**: Personal data belongs strictly in database tables and must never be written to application logs or error responses.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    leads ||--o{ qualifications : "has"
    leads ||--o{ lead_scores : "has"
    leads ||--o{ activities : "logs"
    leads ||--o{ webhook_events : "originates_from"
    leads ||--o{ outbound_messages : "receives"
    leads ||--o{ human_handoffs : "escalates_to"

    leads {
        int id PK
        string name
        string email
        string normalized_email
        string phone
        string normalized_phone
        string company
        string primary_source
        string status
        string owner
        datetime created_at
        datetime updated_at
    }

    qualifications {
        int id PK
        int lead_id FK
        text need
        numeric budget_amount
        string currency
        string timeline
        boolean decision_maker
        string location
        string purchase_intent
        json missing_fields
        json extracted_fields
        json evidence
        float extraction_confidence
        string model_name
        string prompt_version
        datetime created_at
    }

    lead_scores {
        int id PK
        int lead_id FK
        int numerical_score
        string category
        text reason
        float confidence
        json signals
        string rubric_version
        datetime created_at
    }

    activities {
        int id PK
        int lead_id FK
        string event_type
        text description
        json metadata
        datetime created_at
    }

    webhook_events {
        int id PK
        string source
        string external_event_id
        string payload_hash
        string processing_status
        int lead_id FK
        int attempt_count
        text error_summary
        datetime received_at
        datetime processed_at
    }

    outbound_messages {
        int id PK
        int lead_id FK
        string action_key UK
        string channel
        string message_type
        text message_body
        string delivery_status
        int attempt_count
        datetime created_at
        datetime delivered_at
    }

    human_handoffs {
        int id PK
        int lead_id FK
        text reason
        string status
        string assigned_to
        datetime created_at
        datetime resolved_at
    }

    failed_events {
        int id PK
        string event_type
        string event_reference
        string error_type
        text error_message
        int retry_count
        string status
        datetime created_at
        datetime resolved_at
    }
```

---

## 3. Table Reference

### A. `leads` (`app/database/models/lead.py` — `Lead`)

- **Purpose**: Canonical CRM lead entity consolidating contact attributes, ownership, and lifecycle status across all acquisition channels.
- **Key Columns**:
  - `id` (PK)
  - `name`, `email`, `normalized_email`, `phone`, `normalized_phone`, `company`
  - `primary_source` (required, e.g., `instagram`, `website_form`)
  - `status` (default `"new"`), `owner`
  - `created_at`, `updated_at` (UTC timestamps)
- **Indexes**: `normalized_email`, `normalized_phone`, `primary_source`, `status`, `owner`.

### B. `qualifications` (`app/database/models/qualification.py` — `Qualification`)

- **Purpose**: Stores immutable structured qualification snapshots produced by LLM extraction, preserving model and prompt provenance.
- **Key Columns**:
  - `id` (PK), `lead_id` (FK -> `leads.id`, `ON DELETE CASCADE`)
  - `need`, `budget_amount` (`Numeric(14, 2)`), `currency`, `timeline`, `decision_maker`, `location`, `purchase_intent`
  - `missing_fields` (`JSON` list), `extracted_fields` (`JSON` object), `evidence` (`JSON` object)
  - `extraction_confidence`, `model_name`, `prompt_version`, `created_at`
- **Constraints & Indexes**: Check constraint ensuring `extraction_confidence` is between `0.0` and `1.0` when present; indexes on `lead_id` and `created_at`.

### C. `lead_scores` (`app/database/models/lead_score.py` — `LeadScore`)

- **Purpose**: Records Hot/Warm/Cold scoring evaluations and the signals and rubric version used.
- **Key Columns**:
  - `id` (PK), `lead_id` (FK -> `leads.id`, `ON DELETE CASCADE`)
  - `numerical_score`, `category`, `reason`, `confidence`, `signals` (`JSON`), `rubric_version`, `created_at`
- **Constraints & Indexes**: Check constraints ensuring `numerical_score >= 0` and `confidence` in `[0.0, 1.0]` when present; indexes on `lead_id`, `category`, `created_at`.

### D. `activities` (`app/database/models/activity.py` — `Activity`)

- **Purpose**: Chronological audit log of lead lifecycle events (capture, enrichment, scoring, escalation, messaging).
- **Key Columns**:
  - `id` (PK), `lead_id` (FK -> `leads.id`, `ON DELETE CASCADE`)
  - `event_type`, `description`, `metadata` (`JSON`, mapped to Python attribute `event_metadata` to avoid colliding with `Base.metadata`), `created_at`
- **Indexes**: `lead_id`, `event_type`, `created_at`.

### E. `webhook_events` (`app/database/models/webhook_event.py` — `WebhookEvent`)

- **Purpose**: Tracks raw inbound webhook deliveries, payload hashes, processing attempts, and prevents duplicate ingestion.
- **Key Columns**:
  - `id` (PK), `source`, `external_event_id`, `payload_hash`, `processing_status` (default `"received"`)
  - `lead_id` (nullable FK -> `leads.id`, `ON DELETE SET NULL`), `attempt_count`, `error_summary`, `received_at`, `processed_at`
- **Constraints & Indexes**: Composite unique constraint `uq_webhook_events_source_external_event_id` on `(source, external_event_id)`; indexes on `source`, `payload_hash`, `processing_status`, `lead_id`, `received_at`.

### F. `outbound_messages` (`app/database/models/outbound_message.py` — `OutboundMessage`)

- **Purpose**: Persists outbound follow-up communications and enforces idempotent action execution.
- **Key Columns**:
  - `id` (PK), `lead_id` (FK -> `leads.id`, `ON DELETE CASCADE`)
  - `action_key`, `channel`, `message_type`, `message_body`, `delivery_status` (default `"pending"`), `attempt_count`, `created_at`, `delivered_at`
- **Constraints & Indexes**: Unique constraint `uq_outbound_messages_action_key` on `(action_key)`; indexes on `lead_id`, `channel`, `delivery_status`, `created_at`.

### G. `human_handoffs` (`app/database/models/human_handoff.py` — `HumanHandoff`)

- **Purpose**: Escalation queue for low-confidence extractions or sensitive leads requiring human review.
- **Key Columns**:
  - `id` (PK), `lead_id` (FK -> `leads.id`, `ON DELETE CASCADE`)
  - `reason`, `status` (default `"pending"`), `assigned_to`, `created_at`, `resolved_at`
- **Indexes**: `lead_id`, `status`, `assigned_to`, `created_at`.

### H. `failed_events` (`app/database/models/failed_event.py` — `FailedEvent`)

- **Purpose**: Dead-letter tracking table for pipeline failures that need inspection or retry.
- **Key Columns**:
  - `id` (PK), `event_type`, `event_reference`, `error_type`, `error_message`, `retry_count`, `status` (default `"open"`), `created_at`, `resolved_at`
- **Indexes**: `event_type`, `event_reference`, `status`, `created_at`.

---

## 4. Schema Migration Workflow (Alembic)

Alembic is configured in `alembic.ini` and `migrations/env.py` to automatically discover all models imported by `app/database/models/__init__.py` and read `DATABASE_URL` from `app.core.config.get_settings()`.

1. **Modify or add ORM models** under `app/database/models/` and export any new models in `app/database/models/__init__.py`.
2. **Generate a migration**:
   ```bash
   python -m alembic revision --autogenerate -m "describe_change"
   ```
3. **Review the generated script** in `migrations/versions/` (verify `upgrade()` and `downgrade()`, data backfills if needed, and batch operations for SQLite).
4. **Apply migrations**:
   ```bash
   python -m alembic upgrade head
   ```
5. **Rollback if needed**:
   ```bash
   python -m alembic downgrade -1
   ```
