# LeadFlow AI — Routing, Status Lifecycle & Action Orchestration (Phase 4)

## 1. Routing Architecture

```mermaid
flowchart TD
    A["Persisted Qualification"] --> B["LeadScoringEngine (lead_scoring_v1)"]
    B --> C["Numerical Score + Confidence"]
    C --> D{"Opt-Out?"}
    D -->|Yes| O["OPTED_OUT: Suppress Communication"]
    D -->|No| E{"Sensitive Flag?"}
    E -->|Yes| H["HUMAN_HANDOVER (HumanHandoff)"]
    E -->|No| F{"Conflicts or Confidence < 0.70?"}
    F -->|Yes| R["HUMAN_REVIEW (HumanHandoff)"]
    F -->|No| G{"Score Category"}
    G -->|HOT >= 75| HOT{"Rate Limit < 3?"}
    HOT -->|Yes| HI["Simulated Consultation Invitation"]
    HOT -->|No| RL["Suppress + Human Review"]
    G -->|WARM 40-74| WARM{"Rate Limit < 3?"}
    WARM -->|Yes| WF["Simulated Personalized Follow-Up"]
    WARM -->|No| RL
    G -->|COLD 0-39| CP["Park Lead (PARKED)"]
```

---

## 2. Category Actions & Simulation Mode

- **HOT (`hot_consultation`)**: Renders `prompts/follow_up/v1/hot.md` with safe name/need fallbacks and `CONSULTATION_BOOKING_URL` (only if configured; never invents dates or slot availability).
- **WARM (`personalized_followup`)**: Renders `prompts/follow_up/v1/warm.md` using one relevant missing-information question without repeating already-known fields.
- **COLD (`park_lead`)**: Parks the lead in `parked` status without sending aggressive sales messages.
- **Simulation Mode (`SIMULATION_MODE=true`)**: Phase 4 defaults to simulation mode. `SimulatedDeliveryService` persists complete `OutboundMessage` rows with `delivery_status="simulated"` and `delivered_at=null`, logs `action.simulated`, and returns `is_simulated=true`, `external_delivery_executed=false`. No external email, WhatsApp, or Instagram DM APIs are called.

---

## 3. Human Handover & Review Queue

`HandoffService` ([app/services/handoff_service.py](file:///D:/LeadFlowAI/app/services/handoff_service.py)) creates `HumanHandoff` records for:
`low_confidence`, `complaint`, `legal_threat`, `abusive_content`, `human_requested`, `conflicting_identity_or_evidence`, `message_limit_exceeded`, and `repeated_processing_failure`.

- Active handovers (`pending` / `in_review`) are deduplicated per `(lead_id, reason)`.
- `GET /api/v1/review-queue` lists paginated pending/resolved tickets.
- `POST /api/v1/review-queue/{handoff_id}/resolve` requires `reviewer_id` and `resolution_reason`, updates `resolved_by`/`resolution_note`/`resolved_at`, optionally transitions `Lead.status` via `StatusManager`, and records `handoff.resolved`.

---

## 4. Opt-Out Protection & Per-Lead Rate Limits

- **Opt-Out Protection**: Checked at routing time AND re-checked immediately before committing an `OutboundMessage`. Opted-out leads transition to `opted_out`, cannot be reactivated by automated routes, and suppress all outbound communication.
- **Rate Limiting (`MAX_AUTOMATED_MESSAGES_PER_LEAD=3`)**: Counts non-`human_authored` `OutboundMessage` rows across the lead's lifetime. When the limit is reached, automated messaging is suppressed, `action.suppressed` is recorded, and a `message_limit_exceeded` handoff is created.

---

## 5. Status Lifecycle (`StatusManager`)

Valid statuses: `new`, `qualifying`, `awaiting_information`, `scored`, `follow_up_sent`, `handed_over`, `parked`, `closed`, `opted_out`.

- Every transition is enforced in [app/services/status_manager.py](file:///D:/LeadFlowAI/app/services/status_manager.py) and logged as `lead.status_changed`.
- Invalid transitions raise `409 Conflict`.
- `closed` requires `authorized_reopen=True` to reopen; `opted_out` cannot transition back automatically.

---

## 6. Action Idempotency & Failure Paths

- Outbound actions build a deterministic `action_key`:
  `lead:{lead_id}:qual:{qualification_id}:rubric:{rubric_version}:action:{action_type}`
- Protected by `uq_outbound_messages_action_key` in SQLite/PostgreSQL.
- Re-running `POST /route` or `POST /process` for the same qualification returns `is_duplicate_action=true` without duplicating outbound messages or side effects; a new `Qualification` snapshot produces a new eligible `action_key`.
- Concurrent `IntegrityError` races roll back cleanly and return the winner's persisted `OutboundMessage`.
