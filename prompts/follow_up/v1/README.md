# Follow-Up Message Templates (`v1`)

> **Version Reference**: `FOLLOW_UP_TEMPLATE_VERSION=v1` (loaded by `app/actions/templates.py`).

## Design Notes

- Templates use constrained Python string formatting (`{name}`, `{business_need}`, `{booking_clause}`, `{clarification_question}`) rendered locally without unnecessary extra LLM calls.
- **`hot.md`**: Invites qualified HOT leads to schedule a consultation using only a verified `CONSULTATION_BOOKING_URL` when configured, never inventing available calendar slots, pricing, or discounts.
- **`warm.md`**: Acknowledges stated business need and asks **at most one** relevant missing-information question derived from `Qualification`.
- **`cold.md`**: Low-touch acknowledgement noting the inquiry politely without aggressive sales pressure (used only when `include_cold_nurture=True`; default cold policy is `park_lead`).
- Notice: Comment blocks are intentionally kept out of `hot.md`, `warm.md`, and `cold.md` themselves because those files are read verbatim as customer-facing message strings.
