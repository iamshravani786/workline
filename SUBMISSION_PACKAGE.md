# WORKLINE — Final Submission Package

*Complete checklist items 1–13.*

---

## 1. Project Title and Description

**Project Title:** **WORKLINE** — *The Business Workflow Management System*  
**Tagline:** *Every request has a route. Every action has an owner.*

**Description:**  
WORKLINE is an operational, full-stack enterprise business workflow management platform built on the **Meridian Components Pvt Ltd** fictional company kit (`ps2_mock_company_kit.zip`). It turns ordinary-language business requests into validated, auditable, human-approved workflows. Instead of acting as a chatbot or static dashboard, WORKLINE extracts structured request fields deterministically, enforces all ten company policies (`P-01` to `P-10`), builds dependency-aware workflows, coordinates seven departments, enforces named human approvals and separation of duties, executes simulated business actions through mock tools (`POST /email`, `POST /notify`, `POST /po`), maintains append-only decision records, and pinpoints operational bottlenecks from 300 historical completed cases (`2,475` workflow-step rows).

---

## 2. Final Problem Statement and Mapping

**Problem Statement (CodeBharat 2026 — PS 2):**  
Organisations receive procurement, vendor onboarding, software, maintenance, and policy requests via unstructured emails. Manual routing across departments causes policy violations (blacklisted vendors, missing quotes, split purchases, unapproved budget overruns, self-approvals), hidden delays in approval queues, and poor auditability.

| PS 2 Requirement | WORKLINE Implementation | Primary Files |
|---|---|---|
| Understand plain-language requests without inventing data | Deterministic NLP extraction (`Vendor is`, `Supplier name:`, dept, qty, INR amounts, quotes, urgency) + optional backend-only LLM hook + editable review form | `backend/app/nlp.py`, `frontend/src/pages/CreateRequest.tsx` |
| Apply all 10 company policies (`P-01`–`P-10`) strictly | Dedicated rule-based policy engine returning `result`, `evidence`, `reason`, `required_action`, `responsible_person`, `timestamp` (including exact ₹50,000 P-02 ambiguity) | `backend/app/policy_engine.py` |
| Generate dynamic, dependency-aware workflows | Step generator builds only applicable stages with strict sequential prerequisite gating (budget exception runs before purchase approvals) | `backend/app/workflow_engine.py`, `frontend/src/pages/WorkflowCentre.tsx` |
| Keep humans accountable for consequential decisions | Named human approval queue enforcing `P-01` sequence, `P-07` leave/delegation, `P-08` SoD, `P-09` authorisation, and no blanket Director override | `backend/app/routers/approvals.py`, `frontend/src/pages/Approvals.tsx` |
| Execute simulated actions reliably | Preserves `tools/mock_tools.py` (`POST /email`, `POST /notify`, `POST /po`) with unique idempotency keys, local JSONL fallback, failure simulation, and retry | `backend/app/execution.py`, `backend/mock_tools_service.py` |
| Coordinate departments & manage vendors | Department Desk across all 7 departments (+ Management) and Vendor Directory with GST/PAN/bank proof and dual Procurement + Finance onboarding approvals | `backend/app/routers/departments.py`, `backend/app/routers/vendors.py` |
| Maintain transparent records | Append-only `audit_events` with CSV export and per-request **Decision History** view | `backend/app/routers/audit.py`, `frontend/src/pages/DecisionHistory.tsx` |
| Detect bottlenecks from historical data | Pure-Python analytics over all 300 cases / 2,475 steps distinguishing wait vs processing time and external delivery vs internal Finance approval, plus What-If projection simulator | `backend/app/analytics.py`, `frontend/src/pages/ProcessInsights.tsx` |

---

## 3. Proposed Solution and Key Features

**Lifecycle Implemented End-to-End:**  
`REQUEST → UNDERSTANDING → POLICY VALIDATION → WORKFLOW GENERATION → DEPARTMENT COORDINATION → HUMAN APPROVAL → CONTROLLED EXECUTION → EXECUTION HISTORY → PROCESS IMPROVEMENT`

### Key Features Across 10 Modules
1. **Overview:** Live database-driven KPIs (5 primary cards + 4 secondary counters), Work in Progress, Waiting for Approval, Department Activity chart, Process Performance trend, Attention Required, and Recent Activity.
2. **Request Inbox:** Email-style view of all 31 imported requests (`R001`–`R031`) with search, filter, sort, duplicate/follow-up detection (`R031` → `R001`), P-05 split-purchase flags (`R009`/`R010`), and safe reprocessing.
3. **Create Request:** Plain-text or form-only submission with editable review, separate tracking of **submitted quotes** vs **policy-required quotes**, explicit new-vendor notice (`P-03`), and direct grounded policy Q&A (`R014`).
4. **Workflow Centre:** Interactive serpentine React Flow graph (`@xyflow/react`) displaying live step states, proper directional arrows, owner details, policy references, blocking reasons, resolution notes, and chronological activity log.
5. **Approvals:** Human authorisation queue with exact `assigned_approver_id` checks, upstream gate blocker banners, sequential lock, and controlled **Release PO** action.
6. **Department Desk:** Task view across Engineering, IT, Finance, Procurement, HR, Operations, Admin, and Management; prevents manually marking blocked gates or skipping prerequisites.
7. **Vendors:** Full directory from `vendors.csv` plus onboarding workflow requiring GST, PAN, bank proof, and separate Procurement + Finance approvals.
8. **Process Insights:** 6 interactive Recharts visualisations + *"Where Work Gets Stuck"* bottleneck cards + interactive **What-If Simulator** (labelled strictly as projected estimates).
9. **Decision Records:** Searchable append-only audit log with CSV download and **Execution Logs** tab with retry action.
10. **Settings & Policies:** Execution mode switcher (including outage simulation), working-day SLA sweep (`P-06`), 2026 Q4 department budgets, employee leave/delegate roster, and full policy texts (`P01`–`P10`).

---

## 4. Working Prototype / Proof of Concept

- **Live Web Application (Vercel):** https://workline-lime.vercel.app
- **Design Preset:** Navy Blue (`#0F2340`) & Warm Beige (`#F6F1E7`) with clean ivory cards (`#FFFDF9`) and clear heading/body typographic hierarchy.
- **Data Persistence Notice:** Uses pre-seeded SQLite copied to `/tmp/workline.db` on Vercel (ephemeral across cold starts) and supports permanent PostgreSQL via `DATABASE_URL`.
- **Demonstration Disclaimer:** Employee identities (`Demo User` switcher) and mock tool actions are simulated for demonstration; no real emails or purchase orders leave the platform.

---

## 5. Accessible Source Code Repository URL

- **GitHub Repository (Public):** https://github.com/iamshravani786/workline
- **Branch:** `main`

---

## 6. README with Setup Instructions

Complete local setup, test, mock-tools, and deployment instructions are provided in [`README.md`](README.md).

---

## 7. Updated System Architecture

Full architecture diagrams (high-level component flow and strict sequential gate lifecycle), 17-table relational schema, and caching/deployment design are documented in [`ARCHITECTURE.md`](ARCHITECTURE.md).

---

## 8. Demo Video

- **Release Page:** [WORKLINE demo Video (`v1.0-demo`)](https://github.com/iamshravani786/workline/releases/tag/v1.0-demo)
- **Direct Video Download:** [`CB26-055_Offgrid_Demo_video.mp4`](https://github.com/iamshravani786/workline/releases/download/v1.0-demo/CB26-055_Offgrid_Demo_video.mp4) *(354.6 MB)*

---

## 9. Testing Evidence

### A. Automated Backend Test Suite (`pytest -v`)
Command: `python -m pytest -v` (in `backend/`) — **Result: `12 passed` (`0 failed`)**

| Test | What It Verifies | Status |
|---|---|---|
| `test_full_kit_import_demo_cases_and_analytics` | 31 inbox requests, 300 historical cases / 2,475 rows, `R003`/`R005`/`R010`/`R011`/`R029`/`R031`, exact averages (`72.38h`, `75.74h`), end-to-end `R002` PO release + budget deduction, failure/retry | PASSED |
| `test_p01_approval_matrix_boundaries` | ₹25,000 / ₹25,001 / ₹1,50,000 / ₹5,00,001 approval chains | PASSED |
| `test_p02_quotes_and_exact_50k_ambiguity` | Exact ₹50,000 clarification flag, insufficient quotes hold, single-source Procurement Head routing | PASSED |
| `test_p03_blacklisted_pending_and_security_review` | `Apex IT Traders` rejection + Procurement alert, `pending_onboarding` hold, `DataSafe Analytics` IT security review | PASSED |
| `test_p04_budget_exception` | Operations ₹90,000 vs ₹60,000 remaining triggers `budget_exception` | PASSED |
| `test_p05_split_purchase_aggregation` | Two ₹22,000 requests within 7 days aggregate to ₹44,000 and escalate to Dept Head | PASSED |
| `test_p06_urgent_sla_and_escalation` | Valid urgent reason sets 1 working-day SLA; day 3 triggers escalation | PASSED |
| `test_p07_leave_delegation_and_delegate_self_request` | `E05` on leave routes to `E16`; `E16` self-request escalates to `E12` | PASSED |
| `test_p08_p09_self_approval_and_po_release_sod` | Blocks self-approval (`403`), early PO (`409`), approver PO release (`403`); distinct releaser succeeds idempotently | PASSED |
| `test_nlp_vendor_extraction_department_and_quote_separation` | `Vendor is`, `Vendor name is`, `Supplier is`, `Supplier name:`, `HR` dept extraction, `"20 SSD"` item, `quote_count=None` vs `required_quote_count=2` | PASSED |
| `test_budget_gate_and_strict_authorization_order` | Over-budget `budget_exception` runs #1; Director cannot bypass Finance Head (`403`); early PO blocked (`409`); Finance approval clears `budget_check` and unlocks `dept_head` | PASSED |
| `test_missing_quotes_blocks_budget_exception_and_approvals` | Missing quotes halt `quote_verification`; `budget_check` and all approvals remain strictly `pending` | PASSED |

### B. Frontend Production Build
Command: `cd frontend && npm run build` (`tsc -b && vite build`)  
- **Result:** `0` TypeScript errors, `2032` modules transformed, clean Vite production bundle (`dist/index.html`, `dist/assets/index-*.css`, `dist/assets/index-*.js`).

### C. Live Vercel Production Verification (`https://workline-lime.vercel.app`)
- **HTTP & Caching:** `/` (`200`, `Cache-Control: no-store, no-cache, must-revalidate, max-age=0`), hashed `.js`/`.css` (`200`), nonexistent `/assets/nonexistent-old.js` (`404` JSON), `/api/health` (`200`).
- **NLP Extraction (`POST /api/requests/extract`):** Input `"We need 20 SSD for the HR department.\nTotal cost is 70000.\nVendor is Susheela Kumai."` returned `category="procurement"`, `department_name="HR"`, `vendor_name="Susheela Kumai"`, `is_new_vendor=True`, `item_description="20 SSD"`, `quantity=20`, `total_amount_inr=70000.0`, `quote_count=None`, `required_quote_count=2`, `missing_fields=["quotes (2 written quotes required)"]`.
- **Live Strict Gate Test (`R032` — Operations ₹90,000 vs ₹60,000 remaining, 2 quotes):**
  - Arjun Mehta early `dept_head` approval → `409` (blocked by step #1 `budget_exception`)
  - Arjun Mehta override attempt on `budget_exception` → `403` (assigned to Lakshmi Iyer)
  - Early PO release → `409` (request status `waiting_approval`)
  - Lakshmi Iyer approves `budget_exception` → `200`, `budget_check` flipped to `completed` with resolution note, `dept_head` unlocked to `waiting`.
- **Headless Chrome Screenshot Check (1440×900):** Verified live Navy & Beige Overview renders cleanly with `31` requests, `27` active workflows, `48` pending approvals, `12` overdue tasks, and `Budget Exception` (`Lakshmi Iyer`, `P-04`) ordered first.

---

## 10. List of APIs and Third-Party Services Used

### Internal Backend REST APIs (FastAPI — 31 Endpoints)
| Group | Endpoints |
|---|---|
| Health | `GET /api/health` |
| Overview | `GET /api/overview` |
| Requests | `GET /api/requests`, `POST /api/requests/extract`, `POST /api/requests`, `GET /api/requests/{id}`, `PATCH /api/requests/{id}`, `POST /api/requests/{id}/process`, `POST /api/requests/{id}/release-po`, `GET /api/requests/{id}/decision-history` |
| Workflows | `GET /api/workflows`, `GET /api/workflows/{request_id}`, `POST /api/workflows/steps/{step_id}/status` |
| Approvals | `GET /api/approvals`, `GET /api/approvals/{approval_id}`, `POST /api/approvals/{approval_id}/decide` |
| Departments | `GET /api/departments`, `GET /api/departments/desk` |
| Vendors | `GET /api/vendors`, `GET /api/vendors/{vendor_id}`, `POST /api/vendors`, `PATCH /api/vendors/{vendor_id}/documents`, `POST /api/vendors/{vendor_id}/approve` |
| Analytics | `GET /api/analytics`, `POST /api/analytics/what-if` |
| Audit & Executions | `GET /api/audit`, `GET /api/audit/export`, `GET /api/executions`, `POST /api/executions/{log_id}/retry` |
| Policies | `GET /api/policies`, `POST /api/policies/ask` |
| Settings & Org | `GET /api/settings`, `PATCH /api/settings`, `GET /api/users`, `GET /api/budgets`, `POST /api/sla/run` |

### Simulated Mock Execution Endpoints (from supplied `tools/mock_tools.py`)
- `POST /email` — `{"to", "subject", "body"}`
- `POST /notify` — `{"to", "text"}`
- `POST /po` — `{"vendor", "amount", "approved_by", ...}` (requires named human approver)

### External / Third-Party Services & Libraries
- **Hosting / Deployment:** Vercel (Python Serverless + static frontend build). Optional Render + PostgreSQL blueprint (`render.yaml`).
- **Fonts:** Google Fonts (`Inter`, `Manrope`, `DM Sans`).
- **Paid External APIs:** **None required.** An optional backend-only `LLM_PROVIDER` / `LLM_API_KEY` hook exists in `config.py` and `nlp.py`, defaulting to `none` (100% offline deterministic operation).
- **Core Open-Source Libraries:**
  - *Frontend:* React 18, TypeScript, Vite, Tailwind CSS, `@xyflow/react` (React Flow), Recharts, Framer Motion, Lucide React.
  - *Backend:* Python 3.12/3.13, FastAPI, Pydantic v2, `pydantic-settings`, SQLAlchemy 2.0, `python-dotenv`, `httpx`, `pytest`.

---

## 11. AI Tools and Usage Declaration

- **Runtime Product Behaviour:** WORKLINE **does not require or call any paid AI API** at runtime. Request extraction, policy Q&A, policy validation (`P-01`–`P-10`), workflow orchestration, separation of duties, and historical bottleneck analytics run 100% deterministically using Python rules, regex patterns, SQLAlchemy, and statistics. No AI/GPT/Copilot/Bot terminology is used in the product branding or UI.
- **Development Assistance:** AI coding assistance (**Antigravity**) was used during development to scaffold code, design the Navy & Beige UI layout, diagnose bugs (vendor regex, workflow arrow routing, strict budget-exception gating, browser caching headers), write unit/integration tests, and prepare deployment and documentation files. All generated code, data imports, policy outputs, tests, and live deployments were verified against the supplied **Meridian Components Pvt Ltd** kit.

---

## 12. Team Contribution Declaration

| Member Name | Email / GitHub | Contribution Area | Share (%) |
|---|---|---|---:|
| Shravani Yadav | `iamshravani786@gmail.com` · [github.com/iamshravani786](https://github.com/iamshravani786) | Project direction, requirement analysis, system integration, testing, GitHub repository management and Vercel deployment. | 30% |
| Disha Raikar | [github.com/Disha-r26](https://github.com/Disha-r26) | Team coordination, frontend development, dashboard UI, responsive interface design and user interaction workflows. | 25% |
| Katyani Kumari | [github.com/katyanikumari7-sys](https://github.com/katyanikumari7-sys) | Database design and management, data modelling, inventory and workforce records, data validation and frontend integration. | 20% |
| Safanaaz Hadagali | [github.com/safa897](https://github.com/safa897) | Backend development, API integration, authentication, role-based access, workflow processing and server-side functionality. | 25% |
| **Total** | | | **100%** |

---

## 13. Development Summary

1. **Kit Extraction & Data Verification:** Extracted `ps2_mock_company_kit.zip` and verified exact counts and historical metrics (`7` departments, `18` employees with exact leave dates/delegates, `10` vendors, `7` 2026 Q4 budgets, `10` policies `P-01`–`P-10`, `31` requests, `300` cases / `2,475` steps; `delivery` mean wait `75.74h`, `finance_approval` mean wait `72.38h`).
2. **Backend, Policy, Workflow & Execution Build:** Designed 17-table SQLAlchemy schema (SQLite/PostgreSQL), idempotent seeder, deterministic NLP extractor & policy Q&A, all 10 policy evaluators, dynamic workflow engine, mock tool execution with idempotency & retry, and FastAPI REST layer.
3. **Frontend & Redesign:** Built all 10 responsive enterprise modules with React, TypeScript, Vite, Tailwind CSS, Recharts, and React Flow. Redesigned from dark navy to the requested **Navy Blue & Beige** theme (`#0F2340` / `#F6F1E7` / `#FFFDF9`) with simplified copy and clear heading/body typography.
4. **Iterative Bug Fixes & Hardening:**
   - Fixed explicit vendor/supplier regex (`Vendor is`, `Supplier name:`, etc.), explicit department extraction (`HR`), item description extraction (`20 SSD`), and category mis-classification.
   - Separated **policy-required quotes** (`required_quote_count`) from **requester-submitted quotes** (`quote_count`).
   - Fixed React Flow serpentine handle directions so workflow arrows never loop behind nodes.
   - Re-ordered `budget_exception` to Approval #1, blocked downstream steps from advancing past failed gates, removed blanket Director override, added `budget_check` resolution notes, hardened `release_purchase_order` and Department Desk endpoints, and regenerated `backend/workline_clean.db`.
   - Fixed blank white screen caused by cached `index.html` referencing old asset hashes (`Cache-Control: no-store` on HTML, `404` for missing `/assets/*`, React `ErrorBoundary`).
5. **Testing & Deployment:** Verified `12/12` pytest passing, clean Vite production build, live API gate enforcement on Vercel, headless Chrome screenshot rendering, and pushed all source code and documentation to GitHub (`main`).
