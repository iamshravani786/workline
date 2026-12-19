# WORKLINE — Updated System Architecture

**Product:** WORKLINE — The Business Workflow Management System  
**Tagline:** Every request has a route. Every action has an owner.  
**Live Deployment:** https://workline-lime.vercel.app  
**Repository:** https://github.com/iamshravani786/workline

---

## 1. High-Level Architecture

WORKLINE uses a unified single-repository full-stack architecture deployed on Vercel Serverless (`api/index.py` serving both FastAPI `/api/*` endpoints and the compiled React SPA in `frontend/dist`), with full compatibility for standalone local execution and PostgreSQL in production.

```mermaid
flowchart TB
    subgraph Client["Frontend (React 18 + TypeScript + Vite + Tailwind)"]
        UI["10 Modules (Navy & Beige Theme)\nOverview · Inbox · Create · Workflows · Approvals\nDept Desk · Vendors · Insights · Records · Settings"]
        RF["React Flow (@xyflow/react)\nSerpentine Step Graph"]
        RC["Recharts\nHistorical Bottleneck Analytics"]
        EB["ErrorBoundary + No-Store Cache Guard"]
    end

    subgraph Serverless["Vercel Entrypoint / FastAPI Backend (Python 3)"]
        API["REST API Layer (10 Routers, 31 Endpoints)\nX-Demo-User-Id Identity Resolver"]
        NLP["Extraction & Policy Q&A Engine\n(backend/app/nlp.py)\nDeterministic NLP + Optional LLM Hook"]
        POL["Policy Validation Engine\n(backend/app/policy_engine.py)\nAll 10 Rules: P-01 to P-10"]
        WF["Dynamic Workflow Engine\n(backend/app/workflow_engine.py)\nStrict Sequential Gates & SoD"]
        EXEC["Controlled Execution Service\n(backend/app/execution.py)\nIdempotency Keys + Retry"]
        ANA["Pure-Python Analytics Engine\n(backend/app/analytics.py)\n300 Cases / 2,475 Steps + What-If"]
    end

    subgraph Storage["Data & Execution Targets"]
        DB[("SQLAlchemy 2.0 ORM\nSQLite (local / /tmp on Vercel)\nPostgreSQL-compatible via DATABASE_URL")]
        MOCK["Mock Execution Tools\nPOST /email · POST /notify · POST /po\n(tools/mock_tools.py or tools_log.jsonl)"]
        KIT["Meridian Components Kit\norg/ · policies/ · requests/ · history/"]
    end

    UI --> EB --> API
    RF --> API
    RC --> API
    API --> NLP
    API --> POL
    API --> WF
    API --> EXEC
    API --> ANA
    NLP --> DB
    POL --> DB
    WF --> DB
    WF --> EXEC
    EXEC --> MOCK
    EXEC --> DB
    ANA --> DB
    KIT -.->|"Idempotent Seed (seed.py)"| DB
```

---

## 2. Strict Request-to-Completion Lifecycle

Every procurement request passes through enforced sequential gates. Once any gate is `blocked` or `waiting`, **no downstream step or approval can advance** until the blocking gate is resolved.

```mermaid
flowchart LR
    S1["1. Request Received\n(P-10)"] --> S2["2. Intent Extraction\n(Deterministic NLP)"]
    S2 --> S3["3. Split-Purchase Check\n(P-05 · 7-day agg.)"]
    S3 --> S4["4. Vendor Check\n(P-03 · Approved/Blocked)"]
    S4 --> S5["5. Quote Verification\n(P-02 · 0/2/3 or ₹50k clarify)"]
    S5 --> S6["6. Budget Check\n(P-04 · 2026Q4 remaining)"]
    S6 -->|"Over Budget"| BE["Budget Exception\nFinance Head (E11)\nApproval #1"]
    BE -->|"Clears Step 6"| AP["Sequential Approvals\n(P-01 · P-07 · P-08 · P-09)"]
    S6 -->|"Within Budget"| AP
    AP --> PO["PO Release\nDistinct Human Releaser\n(POST /po)"]
    PO --> DONE["Notify Requester & Close\n(P-06 · P-10)"]
```

### Key Architectural Guarantees
1. **Budget Exception Precedes Approvals:** For over-budget requests (once P-05, P-03, P-02 clear), `budget_exception` (Finance Head `E11`) is strictly Approval #1. Approving it marks `budget_check` as `completed` with a resolution note and updates `P-04` to `Passed`. Rejecting it marks `budget_check` as `rejected`.
2. **No Blanket Director Override:** Only the exact resolved `assigned_approver_id` (already accounting for `P-07` leave/delegation and `P-08` self-approval escalation) can approve or reject an approval step.
3. **Separation of Duties (`P-08`) & Human Authorisation (`P-09`):** Requesters cannot approve their own requests; purchase approvers cannot release the PO; Department Desk endpoints cannot manually complete blocked policy gates or skip incomplete prerequisites.
4. **Idempotent Execution:** Every simulated `POST /email`, `POST /notify`, and `POST /po` call uses a unique `idempotency_key` in `execution_logs`, preventing duplicate PO releases or duplicate alerts while supporting safe retry on failed attempts.

---

## 3. Relational Database Schema (17 Tables)

| Table | Purpose |
|---|---|
| `departments` | 7 Meridian departments (+ Management) and department head links |
| `users` | 18 employees (`E01`–`E18`) with manager hierarchy, leave windows, and delegates |
| `vendors` | 10+ vendors with status (`approved`, `blacklisted`, `pending_onboarding`), GST/PAN/bank flags, dual approvals |
| `budgets` | 2026 Q4 departmental allocated, spent, reserved, and remaining INR budgets |
| `policies` | Full markdown text and summaries for `P01`–`P10` |
| `requests` | Incoming and user-submitted requests (`R001`–`R031+`), extracted fields, split/duplicate links |
| `request_items` | Line-item breakdown per request |
| `policy_evaluations` | Per-request result, evidence, reason, required action, and owner for every policy |
| `workflow_instances` | Active/completed workflow metadata, SLA days per step, and current step pointer |
| `workflow_steps` | Ordered steps with dependencies (`depends_on_json`), owner, status, timestamps, and resolution notes |
| `approvals` | Sequential human approval records with delegation/escalation lineage |
| `notifications` | Dispatched email and in-app notification records linked to `execution_logs` |
| `purchase_orders` | Draft/released PO records storing approver IDs and distinct releaser |
| `audit_events` | Append-only decision trail (`who`, `when`, `policy_ref`, `reason`, state transitions) |
| `execution_logs` | Idempotent log of every mock tool call (`email`, `notify`, `po`) and retry count |
| `historical_cases` | All 300 completed historical cases (`2,475` step rows) with computed `wait_hours` & `processing_hours` |
| `process_insights` | Pre-computed bottleneck summary per stage with external/internal tagging |

---

## 4. Deployment & Caching Design

- **Frontend Assets:** Compiled by Vite into `frontend/dist`. Served from `api/index.py` with `Cache-Control: public, max-age=31536000, immutable` on hashed `.js`/`.css` assets.
- **SPA Entrypoint:** `index.html` is served with `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` so stale tabs never reference deleted JS bundle hashes. Missing `/assets/*` and `/api/*` paths return explicit `404` JSON responses rather than HTML.
- **Client Resilience:** Root React `ErrorBoundary` in `frontend/src/main.tsx` catches unexpected render errors and provides a one-click reload action.
- **Serverless Database:** On Vercel (read-only app filesystem), `api/index.py` copies the cleanly pre-seeded `backend/workline_clean.db` to `/tmp/workline.db`. Setting `DATABASE_URL` to a managed PostgreSQL connection string enables permanent multi-instance persistence with zero code changes.
