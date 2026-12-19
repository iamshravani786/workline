# WORKLINE

**The Business Workflow Management System.**  
*Every request has a route. Every action has an owner.*

WORKLINE is a full-stack enterprise business workflow management platform built on the **Meridian Components Pvt Ltd** fictional company kit (`ps2_mock_company_kit.zip`). It receives ordinary-language requests, extracts structured information deterministically (with an optional backend-only language model hook), enforces all ten company policies (P-01 to P-10), generates dynamic dependency-aware workflows, coordinates seven departments, enforces human approvals and separation of duties, executes simulated business actions through `mock_tools.py`, records append-only audit trails, and diagnoses bottlenecks from 300 historical completed cases (2,475 workflow-step records).

---

## Architecture

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Recharts, React Flow (`@xyflow/react`), Lucide React
- **Backend:** Python 3, FastAPI, Pydantic v2, SQLAlchemy 2.0, Pandas/NumPy
- **Database:** SQLite locally (`backend/workline.db`), PostgreSQL-compatible via `DATABASE_URL`
- **Mock Execution Tools:** Preserves `data/kit/ps2_mock_company/tools/mock_tools.py` (`POST /email`, `POST /notify`, `POST /po`) with idempotency protection and retry support
- **No Paid API Required:** Core intake, extraction, policy Q&A, validation, workflow orchestration, execution, and analytics operate 100% offline.

---

## Modules

1. **Overview** — Live database KPIs, Work in Progress, Waiting for Approval, Department Activity, Attention Required, Recent Activity, and historical trend chart
2. **Request Inbox** — Email-style inbox of all 31 supplied requests (`R001`–`R031`) with search, filtering, sorting, duplicate/follow-up detection, P-05 split-purchase flags, and safe reprocessing
3. **Create Request** — Plain-language email-style input or structured form with editable extraction review before confirmation; policy enquiries answered directly from `P01..P10`
4. **Workflow Centre** — Interactive React Flow process graph reflecting real backend workflow steps, dependencies, owners, policies, and chronological timeline
5. **Approvals** — Human authorisation queue enforcing P-01 sequence, P-07 leave/delegation, P-08 separation of duties, P-09 named human sign-off, and controlled PO release
6. **Department Desk** — Coordinated task desk across Engineering, IT, Finance, Procurement, HR, Operations, Admin, and Management
7. **Vendors** — Directory from `vendors.csv` (`approved`, `blacklisted`, `pending_onboarding`) plus new vendor onboarding requiring GST, PAN, bank proof, and dual Procurement + Finance approvals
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

Tests cover all ten policies (`P-01` to `P-10`), exact ₹50,000 boundary ambiguity, blacklisted/pending/security-review vendor rules, budget exceptions, 7-day split-purchase aggregation, working-day SLA escalation, leave & delegate self-request escalation, separation of duties on approvals & PO release, idempotency, failure/retry execution, and full dataset analytics verification.

---

## Key Demonstration Cases

- **Case A (`R005`)** — Blacklisted vendor `Apex IT Traders` rejected automatically under `P-03`; Procurement notified via mock tool.
- **Case B (`R003`)** — ₹1,80,000 order with only 1 quote held under `P-02` (2 required) and flagged for Operations budget shortfall (`P-04`).
- **Case C (`R007` & `R008`)** — Leave/delegation & self-approval routing checked strictly against `received_at` date and `employees.csv` leave windows (`E05` on leave `2026-11-09` to `2026-11-20`, delegate `E16`).
- **Case D (`R011`)** — `DataSafe Analytics` HR software requires IT security review (`P-03`) before sequential Dept Head and Finance Head approvals.
- **Case E (`R009` & `R010`)** — Two ₹22,000 purchases from `Karnataka Furniture Works` aggregated to ₹44,000 under `P-05`, bumping approval tier from Line Manager to Department Head (delegated from `E05` to `E16`).
- **Case F (`R029`)** — ₹6,20,000 server with 3 quotes triggers Department Head, Finance Head, Director, and Finance budget exception approvals (`P-01`, `P-04`, `P-09`).
- **Case G (Process Insights)** — Live calculations verify Vendor Delivery (`75.74h`, external) and Finance Approval (`72.38h`, internal, 103 observations) with an interactive What-If projection simulator.

---

## Deployment

### Backend + PostgreSQL (Render)
Use the included `render.yaml` blueprint. Set `CORS_ORIGINS` to your deployed frontend URL.

### Frontend (Vercel)
Deploy the `frontend/` directory (`vercel.json` included). Set `VITE_API_URL` to your deployed backend base URL (e.g., `https://workline-api.onrender.com`).

> **Note:** Employee identities and mock tool actions are clearly labelled as demonstration functionality. No real external emails or purchase orders leave your machine.
