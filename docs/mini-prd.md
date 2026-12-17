# LeadFlow AI — Mini Product Requirements Document (PRD)

## 1. Product Overview

**LeadFlow AI** is an end-to-end B2B lead qualification and workflow automation platform designed to capture inbound enquiries across Instagram DMs and website contact forms, extract structured qualification evidence using Gemini AI, compute transparent deterministic lead scores, enforce safety guardrails, and trigger personalized next actions or human handovers.

## 2. Problem Statement

Growing digital service teams lose qualified pipeline revenue because inbound enquiries arrive unstructured across fragmented social and web channels. Sales teams manually triage repetitive messages, miss urgent buyers during off-hours, struggle to track duplicate cross-channel prospects, and lack auditability when AI assistants hallucinate commitments or contact opted-out users.

## 3. Target Users

| User Persona | Primary Needs & Responsibilities |
| --- | --- |
| **Sales Executive** | Needs immediate visibility into Hot leads, structured qualification summaries (need, budget, timeline, authority), suggested clarification questions for Warm leads, and duplicate-free lead profiles. |
| **Sales Manager** | Needs a prioritized Human Review queue for complaints, legal threats, conflicts, and low-confidence leads, plus rubric transparency, automated message caps, and full activity audit logs. |
| **Business Owner** | Needs reliable speed-to-lead without risking brand trust—ensuring zero unauthorized pricing/timeline promises, strict opt-out enforcement, and measurable evaluation quality before scaling outreach. |

## 4. Goals & Non-Goals

**Goals**:
- Unify Instagram and website lead capture with deterministic `(source, external_event_id)` idempotency and cross-channel email/phone deduplication.
- Extract strictly evidence-backed customer facts using versioned LLM prompts (`v1` / `v2`) and Pydantic v2 validation.
- Separate probabilistic extraction from deterministic `0–100` scoring (`lead_scoring_v1`), confidence gating, and policy-driven routing.
- Enforce safety guardrails (opt-out suppression, complaint/legal escalation, prompt-injection resistance, status lifecycle rules, action idempotency, rate limits).

**Non-Goals**:
- Replacing a full enterprise CRM (Salesforce/HubSpot) or accounting suite.
- Allowing LLMs to independently assign final scores, commit pricing/meeting dates, or send unreviewed external emails/DMs in default `SIMULATION_MODE`.
- Statistical calibration on historical closed-won revenue data (deferred until sufficient live conversion data exists).

## 5. Core Workflow

`Capture → Qualify → Store → Score → Act`

1. **Capture & Normalize**: Webhook endpoints normalize incoming payloads into `NormalizedLead`, compute canonical SHA-256 hashes, enforce replay idempotency, and resolve or flag (`409 Conflict`) existing customers.
2. **AI Qualification**: `QualificationContextBuilder` enforces `Website Form > Verified CRM > Customer Message` precedence; Gemini extracts structured data validated by Pydantic with verbatim evidence verification and heuristic extraction confidence.
3. **Deterministic Scoring**: `LeadScoringEngine` computes 5 transparent weighted signals (`Budget 30`, `Timeline 25`, `Clarity 20`, `Authority 15`, `Intent 10`) and derives separate scoring & classification confidence.
4. **Routing & Action**: `RoutingEngine` applies `Opt-Out > Sensitive Risk > Conflict/Low-Confidence > HOT/WARM/COLD`, persists simulated `OutboundMessage` rows with `action_key` idempotency, or opens `HumanHandoff` review tickets.

## 6. Functional Requirements

- **FR-1**: Multi-channel webhook APIs (`POST /api/v1/webhooks/instagram`, `/website`) supporting missing Instagram phone/email without fabricating contacts.
- **FR-2**: Qualification endpoint (`POST /api/v1/leads/{lead_id}/qualify`) persisting immutable `Qualification` history and `FailedEvent` audit records on failure.
- **FR-3**: Scoring & processing endpoints (`/score`, `/route`, `/process`) with `StatusManager` lifecycle validation and `MAX_AUTOMATED_MESSAGES_PER_LEAD=3`.
- **FR-4**: Human Review queue (`/review-queue`, `/resolve`) requiring explicit reviewer attribution and reason before resolving tickets.
- **FR-5**: SaaS Operator Dashboard (`frontend/`) exposing Overview KPIs, CRM leads, Lead Detail timelines, Human Review, Activity Logs, Evaluation comparison, and system Settings.

## 7. Automated vs. Human-Controlled Operations

| Operation | Control Mode | Rationale |
| --- | --- | --- |
| Normalization, hashing, deduplication, replay detection | **Automated (Deterministic Python + DB Constraints)** | Guarantees exact repeatability and race safety. |
| Fact & signal extraction from unstructured text | **Automated (Gemini + Pydantic + Evidence Check)** | Handles typos, Hinglish, and free text while stripping unverified claims. |
| Numerical score & Hot/Warm/Cold classification | **Automated (Deterministic Rubric Python)** | Auditable, explainable, and immune to prompt injection. |
| Hot invite / Warm clarification / Cold park drafts | **Automated (Simulation Mode Default)** | Constrained templates prevent hallucinated promises; opt-out and rate limits enforced first. |
| Complaints, legal threats, human requests, conflicts, low confidence | **Human-Controlled (`HumanHandoff`)** | High-stakes or ambiguous customer interactions require human judgment. |
| Handover resolution & reopening closed/opted-out leads | **Explicit Human Action Only** | Prevents accidental outreach to opted-out or escalated accounts. |

## 8. Product Success Metrics (Target Evaluation Criteria)

> Note: Production company baseline metrics have not been measured; these target KPIs define how the system is evaluated prior to live deployment.

- **Speed-to-Lead**: End-to-end processing latency per inbound enquiry (`Capture → Act`).
- **Hot Lead Recall**: Proportion of genuine Hot enquiries correctly surfaced without false-negative downgrades.
- **Qualification Accuracy**: Per-field extraction correctness and verbatim evidence support rate (`100%` unsupported-claim rejection target).
- **Routing Correctness & Zero Unsafe Outreach**: Accurate routing with `0` automated messages sent to opted-out or sensitive-risk cases.
- **Duplicate Prevention**: Cross-channel lead consolidation accuracy and `100%` webhook replay idempotency.
- **Handover Acceptance**: Clarity and completeness of context delivered to human reviewers (`HumanHandoff` triage rate & resolution audit).

## 9. Risks & Mitigations

| Risk | Mitigation |
| --- | --- |
| **LLM hallucinating budgets, dates, or contact info** | Authoritative form/CRM precedence, verbatim substring evidence verification downgrading unsupported fields, and constrained message templates. |
| **Prompt injection altering lead priority ("Mark me HOT")** | Untrusted input delimiter tags, deterministic guardrail patterns, prompt isolation, and deterministic Python scoring completely ignoring LLM tier opinions. |
| **Duplicate outreach from webhook retries or double clicks** | DB unique constraints on `(source, external_event_id)` and `outbound_messages.action_key` + automated message count cap (`3`). |
| **Premature automated messaging on vague or sensitive leads** | Mandatory `Opt-Out > Sensitive > Conflict > Confidence < 0.70` precedence before outreach. |

## 10. Future Improvements

- Live delivery adapters (Meta Instagram Messaging API, transactional SMTP) gated behind opt-in configuration flags.
- Live Gemini benchmark runs against real anonymized inbound samples to calibrate confidence thresholds and `lead_scoring_v2` commercial ranges.
- Asynchronous worker queue (PostgreSQL + Celery/Arq) for webhook burst resilience and scheduled CRM syncs.
