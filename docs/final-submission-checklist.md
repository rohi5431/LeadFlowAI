# LeadFlow AI — Final Submission Checklist

Use this checklist before pushing to GitHub and submitting the Prewise Digital evaluation assignment.

## 1. Engineering & Verification Gates

- [x] **Database Migrations**: `python -m alembic upgrade head` applies cleanly up to revision `b852ae02e612` (`add_webhook_workflow_state`).
- [x] **Automated Test Suite**: `python -m pytest -v` passes all **81/81** tests (`0` failures, `0` skips) in isolated in-memory SQLite.
- [x] **Code Linting**: `python -m ruff check .` reports `All checks passed!`.
- [x] **Dataset Validation**: `python -m evaluation.dataset_validation` reports `valid: true` (`38` records, `33` unique canonical leads, `0` errors).
- [x] **Mock Evaluation Report**: `python -m evaluation.run_all --mode mock` succeeds (`100.00%` V2 event/canonical accuracy, `100.00%` Hot recall, labeled explicitly as `MOCK`).
- [x] **Live Gemini Verification**: Controlled 8-case live smoke comparison (`evaluation/reports/live_verification.json`) + Scenarios A–D isolated end-to-end runs executed on `gemini-3.5-flash-lite` (`QUALIFICATION_PROMPT_VERSION=v2`, `SIMULATION_MODE=true`).
- [x] **Frontend Build**: `npm run build --prefix frontend` passes (`tsc -b && vite build`, `0` TypeScript errors).

## 2. Security & Hygiene Gates

- [x] `.env` is listed in `.gitignore` and excluded from `git ls-files`.
- [x] `.env.example` contains blank `LLM_API_KEY=` and zero real secrets.
- [x] Git commit history checked (`git log --all -S "AIza"` → zero leaked credentials).
- [x] `data/*.db` and evaluation SQLite databases are ignored by `.gitignore`.
- [x] `SIMULATION_MODE=true` remains enabled (zero external emails/DMs sent).
- [x] `README.md` matches current counts (`81 tests`, `QUALIFICATION_PROMPT_VERSION=v2`, `AUTO_PROCESS_WEBHOOKS=true`).

## 3. Deliverable Artifacts Present

- [x] [README.md](file:///d:/LeadFlowAI/README.md)
- [x] [docs/architecture.md](file:///d:/LeadFlowAI/docs/architecture.md) (end-to-end Mermaid workflow + sequence diagram)
- [x] [docs/database-design.md](file:///d:/LeadFlowAI/docs/database-design.md)
- [x] [docs/scoring-rubric.md](file:///d:/LeadFlowAI/docs/scoring-rubric.md) (one-page rubric)
- [x] [docs/qualification-agent.md](file:///d:/LeadFlowAI/docs/qualification-agent.md) & [prompts/qualification/v1/](file:///d:/LeadFlowAI/prompts/qualification/v1/) + [prompts/qualification/v2/](file:///d:/LeadFlowAI/prompts/qualification/v2/)
- [x] [docs/routing-and-actions.md](file:///d:/LeadFlowAI/docs/routing-and-actions.md)
- [x] [docs/mini-prd.md](file:///d:/LeadFlowAI/docs/mini-prd.md)
- [x] [docs/reflection.md](file:///d:/LeadFlowAI/docs/reflection.md)
- [x] [docs/evaluation-report.md](file:///d:/LeadFlowAI/docs/evaluation-report.md)
- [x] [docs/demo-script.md](file:///d:/LeadFlowAI/docs/demo-script.md)
- [x] [docs/final-verification-report.md](file:///d:/LeadFlowAI/docs/final-verification-report.md)
- [x] Verified desktop screenshots saved in [docs/screenshots/final/](file:///d:/LeadFlowAI/docs/screenshots/final/) (`dashboard.png`, `leads-page.png`, `simulator-modal.png`, `hot-lead-detail.png`)

## 4. Remaining Manual Steps Before Submitting

- [ ] Capture `human-review-queue.png` (`/review`) and `evaluation-dashboard.png` (`/evaluation`) into `docs/screenshots/final/`, and spot-check mobile viewport (`390×844`) navigation in a local browser (blocked in automated browser subagent by `flash` `429` quota exhaustion).
- [ ] Review `git status`, stage changes, and create final submission commit(s) locally (`git add ... && git commit ...`).
- [ ] Push repository to public GitHub (`git push`) and verify `README.md` images/diagrams render cleanly on GitHub.
- [ ] Record the 3–5 minute product walkthrough video using [docs/demo-script.md](file:///d:/LeadFlowAI/docs/demo-script.md) (do not display `.env` or API keys on screen).
- [ ] Submit the GitHub repository URL, demo video link, and supporting notes on the Prewise Digital assignment portal.
