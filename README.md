# WORKLINE

**The Business Workflow Management System.**  
*Every request has a route. Every action has an owner.*

- **Live Deployment (Vercel):** https://workline-lime.vercel.app
- **Source Repository (GitHub):** https://github.com/iamshravani786/workline
- **Architecture:** [`ARCHITECTURE.md`](ARCHITECTURE.md)
- **Full Submission Package:** [`SUBMISSION_PACKAGE.md`](SUBMISSION_PACKAGE.md)

WORKLINE is a full-stack enterprise business workflow management platform built on the **Meridian Components Pvt Ltd** fictional company kit (`ps2_mock_company_kit.zip`). It receives ordinary-language requests, extracts structured information deterministically (with an optional backend-only language model hook), enforces all ten company policies (`P-01` to `P-10`), generates dynamic strictly gated workflows, coordinates seven departments, enforces named human approvals and separation of duties, executes simulated business actions through `mock_tools.py`, records append-only audit trails, and diagnoses bottlenecks from 300 historical completed cases (`2,475` workflow-step records).

---

## Tech Stack & Design

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS (**Navy Blue & Beige** theme), Recharts, React Flow (`@xyflow/react`), Lucide React
- **Backend:** Python 3, FastAPI, Pydantic v2, SQLAlchemy 2.0, pure-Python statistics analytics (zero heavy native dependencies)
- **Database:** SQLite locally (`backend/workline.db` / `backend/workline_clean.db` copied to `/tmp/workline.db` on Vercel), PostgreSQL-compatible via `DATABASE_URL`
- **Mock Execution Tools:** Preserves `data/kit/ps2_mock_company/tools/mock_tools.py` (`POST /email`, `POST /notify`, `POST /po`) with idempotency protection and retry support
- **No Paid API Required:** Core intake, extraction, policy Q&A, validation, workflow orchestration, execution, and analytics operate 100% offline.

---

## Modules

1. **Overview** — Live KPIs, Work in Progress, Waiting for Approval, Department Activity, Attention Required, Recent Activity, and historical trend chart
2. **Request Inbox** — Email-style inbox of all 31 supplied requests (`R001`–`R031`) with search, filtering, sorting, duplicate/follow-up detection, P-05 split-purchase flags, and safe reprocessing
3. **Create Request** — Plain-text or form-only submission with editable extraction review, explicit `Vendor is` / `Supplier name:` recognition, separate **required vs submitted** quote counts, and grounded policy answers
4. **Workflow Centre** — Interactive serpentine React Flow process graph reflecting real backend workflow steps, strict gates, owners, policies, resolution notes, and activity log
5. **Approvals** — Human authorisation queue enforcing P-01 sequence, P-04 budget-exception-first gating, P-07 leave/delegation, P-08 separation of duties, P-09 named human sign-off, and no blanket Director override
6. **Department Desk** — Coordinated task desk across Engineering, IT, Finance, Procurement, HR, Operations, Admin, and Management (blocks bypassing prerequisites)
7. **Vendors** — Directory from `vendors.csv` (`approved`, `blacklisted`, `pending_onboarding`) plus onboarding requiring GST, PAN, bank proof, and separate Procurement + Finance approvals
8. **Process Insights** — Historical analysis over 300 cases / 2,475 step rows (`wait_hours = work_started_at - became_ready_at`), separating external Vendor Delivery (`75.74h`) from internal Finance Approval (`72.38h`), plus an interactive What-If Simulator (projected estimates only)
9. **Decision Records** — Searchable append-only audit log with CSV export and Execution Logs with retry support
10. **Settings** — Mock execution mode switcher (including outage simulation), working-day SLA sweep (P-06), 2026 Q4 budgets, employee leave/delegate directory, and full policy documents (`P01`–`P10`)

---

## Local Setup

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

On startup, WORKLINE automatically creates the relational schema and idempotently imports:
- 7 departments (+ Management)
- 18 employees with leave dates and delegates
- 10 vendors (`approved`, `blacklisted`, `pending_onboarding`)
- 7 quarterly budgets (`2026Q4`)
- 10 company policies (`P-01` to `P-10`)
- 300 completed historical cases (`2,475` workflow-step records)
- 31 incoming requests (`R001`–`R031`), evaluated through the real policy & workflow engine

Interactive API documentation is available at `http://localhost:8000/docs`.

### 2. Optional Mock Tools Server

```bash
cd backend
python mock_tools_service.py
```

Listens on `http://localhost:9000` (`POST /email`, `POST /notify`, `POST /po`) and writes to `tools_log.jsonl`. When port 9000 is not running and `MOCK_TOOLS_MODE=http_with_local_log` (default), WORKLINE records the identical JSONL format locally to `backend/tools_log.jsonl`.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` directly to `http://localhost:8000`.

---

## Automated Tests

```bash
cd backend
pytest -v
```

**12/12 tests pass**, covering all ten policies (`P-01` to `P-10`), exact ₹50,000 boundary ambiguity, blacklisted/pending/security-review vendor rules, budget-exception-first gating, strict approver authorization (no blanket Director override), 7-day split-purchase aggregation, working-day SLA escalation, leave & delegate self-request escalation, separation of duties on approvals & PO release, NLP vendor/department/item extraction and quote-count separation, idempotency, failure/retry execution, and full dataset analytics verification.

---

## Deployment

### Single-Service Deployment (Vercel — Active)
`vercel.json` + `api/index.py` deploy both the React frontend (`frontend/dist`) and FastAPI backend (`/api/*`) on Vercel (`https://workline-lime.vercel.app`) with `Cache-Control: no-store` on `index.html`, `404` for missing `/assets/*`, and a React `ErrorBoundary`.  
Set `DATABASE_URL` in Vercel Project Settings to a managed PostgreSQL database for permanent persistence across serverless cold starts.

### Split Deployment Option (Render + Vercel)
An optional Render + PostgreSQL blueprint is also included in `render.yaml`.

> **Note:** Employee identities and mock tool actions are clearly labelled as demonstration functionality. No real external emails or purchase orders leave the platform.
