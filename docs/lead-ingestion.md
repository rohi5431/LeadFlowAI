# LeadFlow AI — Lead Ingestion, Normalization & CRM Persistence (Phase 2)

## 1. Ingestion Architecture

Phase 2 implements the **Capture → Store** foundation for LeadFlow AI, accepting enquiries from Instagram-style webhooks and website contact forms, normalizing them into a canonical internal representation, enforcing webhook idempotency, performing deterministic cross-channel customer deduplication, and persisting auditable CRM records.

```mermaid
flowchart TD
    A["Instagram / Website"] --> B["FastAPI Webhooks"]
    B --> C["Pydantic Validation"]
    C -->|Malformed Payload| C1["HTTP 422 Validation Error"]
    C --> D["Normalization Engine"]
    D --> E["Idempotency Check"]
    E -->|Duplicate Event| E1["Return Existing Result (HTTP 200)"]
    E -->|Prior Conflict| F1["HTTP 409 Conflict"]
    E --> F["Customer Deduplication"]
    F -->|Email / Phone Conflict| F2["Store Conflict Audit & HTTP 409"]
    F -->|New Customer| G["Create Lead"]
    F -->|Existing Customer| H["Update Lead"]
    G --> I["Store Webhook"]
    H --> I
    I --> J["Activity History"]
    J --> K["Structured Response"]
    G -.->|Unexpected Failure| R["Transaction Rollback & HTTP 500/503"]
    H -.->|Unexpected Failure| R
    I -.->|Unexpected Failure| R
```

---

## 2. API Request Lifecycle

1. **Webhook Receipt**: `POST /api/v1/webhooks/instagram` or `POST /api/v1/webhooks/website` receives the JSON payload.
2. **Pydantic v2 Validation** ([app/schemas/ingestion.py](file:///D:/LeadFlowAI/app/schemas/ingestion.py)):
   - Validates mandatory fields (`event_id`, `message`, plus `sender_id` for Instagram).
   - Validates optional `email` via `EmailStr`, optional `phone` digit count/characters without assuming country codes, and non-negative finite `budget` on website enquiries.
   - Trims surrounding whitespace and converts blank strings to `None`.
3. **Canonical Normalization** ([app/services/normalization.py](file:///D:/LeadFlowAI/app/services/normalization.py)):
   - Produces a `NormalizedLead` ([app/schemas/lead.py](file:///D:/LeadFlowAI/app/schemas/lead.py)) and computes a deterministic SHA-256 `payload_hash`.
4. **Transactional Ingestion** ([app/services/lead_ingestion.py](file:///D:/LeadFlowAI/app/services/lead_ingestion.py)):
   - Enforces `(source, external_event_id)` idempotency, runs deterministic identity matching, creates or enriches `Lead`, updates `WebhookEvent`, appends an `Activity` entry, and commits atomically.
5. **Structured Response**:
   - `201 Created` when a new CRM lead is created.
   - `200 OK` when an existing lead is updated or a duplicate webhook event is safely replayed.
   - `409 Conflict` when incoming identifiers point to conflicting CRM leads.
   - `422 Unprocessable Entity` on invalid payload schema.

---

## 3. Normalization Rules

- **Source**: Normalized to lowercase (`"instagram"`, `"website"`).
- **Whitespace & Blanks**: Leading/trailing whitespace is trimmed; blank strings (`""`, `"   "`) normalize to `None`.
- **Email**: Lowercased (`normalized_email`) while preserving trimmed `email`.
- **Phone**: Formatting characters (` `, `-`, `(`, `)`, `.`) are stripped into `normalized_phone` while preserving any explicit `+` country prefix; missing country codes are **never** inferred.
- **Timestamp**: Optional `timestamp` converts to timezone-aware UTC, falling back to server UTC `datetime.now(UTC)` when omitted.
- **Message & Source Metadata**: Original `message` text and minimal channel metadata (`username` for Instagram; `budget` and `timeline` for website) are preserved on `WebhookEvent` for Phase 3 LLM qualification.

---

## 4. Identity Matching & Conflict Strategy

Deterministic matching priority:
1. Exact `Lead.normalized_email` match.
2. Exact `Lead.normalized_phone` match.
3. Prior processed `WebhookEvent` match on `(source="instagram", external_contact_id=sender_id)` for repeated Instagram DMs without email/phone.

Safety rules:
- Customers are **never** merged by `name`, `username`, `company`, or message similarity alone.
- Verified non-empty fields on an existing `Lead` are **never** overwritten; only missing fields are populated, and `primary_source` is preserved.
- **Identity Conflict (`409 Conflict`)**: If incoming identifiers match more than one existing CRM lead (e.g., email matches Lead A while phone matches Lead B), records are **not** merged. Instead, the `WebhookEvent` is committed with `processing_status="identity_conflict"`, `lead.identity_conflict` activities are appended to the conflicting leads for human resolution, and HTTP `409` is returned.

---

## 5. Idempotency Sequence

1. Check `WebhookEvent` by `(source, external_event_id)`.
2. If found:
   - If `processing_status == "identity_conflict"`, return `409 Conflict`.
   - Otherwise return the linked lead result with `is_duplicate_event=true`, `is_new_lead=false`, and HTTP `200`, without creating new leads or duplicate activities.
3. Insert `WebhookEvent` inside a `SAVEPOINT` (`db.begin_nested()`) backed by the database unique constraint `uq_webhook_events_source_external_event_id`.
4. If a concurrent request wins the race and triggers `IntegrityError`, the savepoint rolls back and the existing event outcome is fetched and returned idempotently.

---

## 6. Transaction & Error Handling Strategy

- All ingestion writes (`WebhookEvent`, `Lead`, `Activity`) share a single SQLAlchemy session transaction.
- Any unexpected exception triggers an explicit `db.rollback()` (plus `get_db()`'s error rollback safety net), preventing partial writes.
- Centralized FastAPI exception handlers ([app/core/exceptions.py](file:///D:/LeadFlowAI/app/core/exceptions.py)) return sanitized JSON error envelopes without exposing stack traces, database paths, SQL statements, secrets, or raw customer PII in logs.
