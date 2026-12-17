# LeadFlow AI — Frontend Dashboard

Modern React + TypeScript + Vite + Tailwind CSS operator console connected directly to the LeadFlow AI FastAPI backend.

## Pages

- **Overview (`/`)**: Real-time DB KPIs, Recharts classification distribution, channel breakdown, timestamp trends, and recent activity feed.
- **Leads (`/leads`)**: Searchable, filterable, sortable, and paginated CRM table (`GET /api/v1/leads`).
- **Lead Detail (`/leads/:leadId`)**: Customer overview, inbound webhook enquiries, AI qualification & verbatim evidence audit, weighted deterministic scoring breakdown, simulated outbound actions, and full activity timeline.
- **Human Review (`/review`)**: Pending & resolved human handover tickets with explicit reviewer attribution (`POST /api/v1/review-queue/{id}/resolve`).
- **Activity Logs (`/activities`)**: System-wide filterable audit trail (`GET /api/v1/activities`).
- **Evaluation (`/evaluation`)**: Verified Phase 5/6 evaluation reports (`MOCK` vs `LIVE` clearly badged), V1 vs V2 comparison, confusion matrices, deduplication/idempotency stats, and failure analysis (`GET /api/v1/evaluation/reports`).
- **Settings (`/settings`)**: Sanitized operational configuration & readiness probe (`GET /api/v1/dashboard/settings` and `/api/v1/ready`).

## Setup & Local Development

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Default backend URL (`frontend/.env`):

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

## Production Build

```bash
npm run build
```
