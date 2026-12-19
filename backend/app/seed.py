import csv
import json
from datetime import datetime
from pathlib import Path
from sqlalchemy.orm import Session
from .analytics import compute_and_store_insights
from .calendar_utils import parse_iso_datetime
from .config import settings
from .models import (
    Budget,
    BusinessRequest,
    Department,
    HistoricalCase,
    Policy,
    User,
    Vendor,
)
from .workflow_engine import process_request


POLICY_FILES = [
    ("P01", "P-01", "Approval matrix (purchases)", "P01_approval_matrix.md"),
    ("P02", "P-02", "Quotes", "P02_quotes.md"),
    ("P03", "P-03", "Vendors", "P03_vendors.md"),
    ("P04", "P-04", "Budget", "P04_budget.md"),
    ("P05", "P-05", "No splitting", "P05_split_purchases.md"),
    ("P06", "P-06", "Response times and escalation", "P06_sla_escalation.md"),
    ("P07", "P-07", "Leave and delegation", "P07_delegation_leave.md"),
    ("P08", "P-08", "Separation of duties", "P08_segregation.md"),
    ("P09", "P-09", "Human authorisation", "P09_human_authorisation.md"),
    ("P10", "P-10", "Records", "P10_record.md"),
]


def _make_email(name: str) -> str:
    clean = name.lower().replace("ms ", "").replace("mr ", "").replace(".", "").strip()
    slug = ".".join(part for part in clean.split() if part)
    return f"{slug}@meridiancomponents.example"


def seed_database(db: Session, *, process_inbox: bool = True) -> dict:
    """
    Idempotent importer for the Meridian Components Pvt Ltd mock company kit.
    Imports:
      - org/company.json & departments
      - org/employees.csv (18 employees with leave dates & delegates)
      - org/vendors.csv (10 vendors with exact statuses & notes)
      - org/budgets_2026Q4.csv (7 department budgets)
      - policies/P01..P10
      - history/past_cases.csv (300 completed cases, 2,475 step records)
      - requests/inbox.json (31 incoming requests)
    """
    kit = Path(settings.kit_dir)
    if not kit.exists():
        raise FileNotFoundError(f"Mock company kit directory not found: {kit}")

    counts = {
        "departments": 0,
        "users": 0,
        "vendors": 0,
        "budgets": 0,
        "policies": 0,
        "historical_steps": 0,
        "requests": 0,
    }

    # 1. Company & Departments
    company_data = json.loads((kit / "org" / "company.json").read_text(encoding="utf-8"))
    for dname in company_data["departments"]:
        if not db.query(Department).filter(Department.name == dname).first():
            db.add(Department(name=dname))
            counts["departments"] += 1
    # Also add Management if Director is in Management
    if not db.query(Department).filter(Department.name == "Management").first():
        db.add(Department(name="Management"))
    db.flush()
    dept_map = {d.name: d for d in db.query(Department).all()}

    # 2. Employees (two-pass for reports_to FK)
    emp_rows = []
    with (kit / "org" / "employees.csv").open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            emp_rows.append(row)

    for row in emp_rows:
        uid = row["id"].strip()
        if not db.query(User).filter(User.id == uid).first():
            dname = row["department"].strip()
            db.add(User(
                id=uid,
                name=row["name"].strip(),
                email=_make_email(row["name"].strip()),
                department_id=dept_map[dname].id if dname in dept_map else None,
                department_name=dname,
                role=row["role"].strip(),
                reports_to=None,
                on_leave_from=row["on_leave_from"].strip() or None,
                on_leave_to=row["on_leave_to"].strip() or None,
                delegate_id=row["delegate"].strip() or None,
                is_demo=True,
            ))
            counts["users"] += 1
    db.flush()

    for row in emp_rows:
        uid = row["id"].strip()
        rep = row["reports_to"].strip() or None
        u = db.query(User).filter(User.id == uid).first()
        if u and rep and u.reports_to != rep:
            u.reports_to = rep
        if u and "head" in u.role.lower() and u.department_name in dept_map:
            dept_map[u.department_name].head_employee_id = u.id
        if u and u.role.lower() == "director" and "Management" in dept_map:
            dept_map["Management"].head_employee_id = u.id
    db.flush()

    # 3. Vendors
    with (kit / "org" / "vendors.csv").open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vid = row["id"].strip()
            if not db.query(Vendor).filter(Vendor.id == vid).first():
                status = row["status"].strip()
                is_approved = (status == "approved")
                db.add(Vendor(
                    id=vid,
                    name=row["name"].strip(),
                    category=row["category"].strip(),
                    status=status,
                    note=row["note"].strip() or None,
                    gst_certificate=is_approved,
                    pan_document=is_approved,
                    bank_proof=is_approved,
                ))
                counts["vendors"] += 1
    db.flush()

    # 4. Budgets (2026Q4)
    with (kit / "org" / "budgets_2026Q4.csv").open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            dname = row["department"].strip()
            existing = db.query(Budget).filter(Budget.department_name == dname, Budget.fiscal_quarter == "2026Q4").first()
            if not existing:
                db.add(Budget(
                    department_name=dname,
                    fiscal_quarter="2026Q4",
                    allocated_inr=float(row["allocated_inr"]),
                    spent_inr=float(row["spent_inr"]),
                    reserved_inr=0.0,
                    remaining_inr=float(row["remaining_inr"]),
                ))
                counts["budgets"] += 1
    db.flush()

    # 5. Policies (P01..P10)
    for pid, code, name, fname in POLICY_FILES:
        if not db.query(Policy).filter(Policy.id == pid).first():
            content = (kit / "policies" / fname).read_text(encoding="utf-8")
            lines = [ln.strip() for ln in content.splitlines() if ln.strip() and not ln.startswith("#")]
            db.add(Policy(
                id=pid,
                code=code,
                name=name,
                file_name=fname,
                content_md=content,
                summary=" ".join(lines)[:280],
            ))
            counts["policies"] += 1
    db.flush()

    # 6. Historical cases (300 cases, 2,475 rows)
    existing_hist = db.query(HistoricalCase).count()
    if existing_hist == 0:
        batch = []
        with (kit / "history" / "past_cases.csv").open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                ready_at = parse_iso_datetime(row["became_ready_at"])
                started_at = parse_iso_datetime(row["work_started_at"])
                comp_at = parse_iso_datetime(row["completed_at"])
                wait_h = max(0.0, (started_at - ready_at).total_seconds() / 3600.0) if (ready_at and started_at) else 0.0
                proc_h = max(0.0, (comp_at - started_at).total_seconds() / 3600.0) if (started_at and comp_at) else 0.0
                step = row["step"].strip()
                batch.append(HistoricalCase(
                    case_id=row["case_id"].strip(),
                    step=step,
                    department=row["department"].strip(),
                    amount_inr=float(row["amount_inr"]),
                    became_ready_at=ready_at,
                    work_started_at=started_at,
                    completed_at=comp_at,
                    outcome=row["outcome"].strip(),
                    wait_hours=round(wait_h, 4),
                    processing_hours=round(proc_h, 4),
                    is_external=(step == "delivery" or row["department"].strip().lower() == "vendor"),
                ))
        db.bulk_save_objects(batch)
        db.commit()
        counts["historical_steps"] = len(batch)
        compute_and_store_insights(db)

    # 7. Incoming sample requests (31 requests)
    inbox_items = json.loads((kit / "requests" / "inbox.json").read_text(encoding="utf-8"))
    users_by_id = {u.id: u for u in db.query(User).all()}
    new_req_ids = []

    for item in inbox_items:
        rid = item["id"].strip()
        if not db.query(BusinessRequest).filter(BusinessRequest.id == rid).first():
            sender_id = item.get("from_id")
            sender_user = users_by_id.get(sender_id)
            req = BusinessRequest(
                id=rid,
                received_at=parse_iso_datetime(item["received_at"]) or datetime.utcnow(),
                sender_name=item["from"].strip(),
                sender_id=sender_id,
                department_name=sender_user.department_name if sender_user else "Unknown",
                subject=item["subject"].strip(),
                body=item["body"].strip(),
                status="new",
            )
            db.add(req)
            new_req_ids.append(rid)
            counts["requests"] += 1
    db.commit()

    # Process newly imported requests chronologically so P-05 split purchases (R009/R010) and duplicates (R031/R001) evaluate cleanly!
    if process_inbox and new_req_ids:
        reqs = (
            db.query(BusinessRequest)
            .filter(BusinessRequest.id.in_(new_req_ids))
            .order_by(BusinessRequest.received_at.asc(), BusinessRequest.id.asc())
            .all()
        )
        # First pass: extract all structured fields so split detection sees peer amounts accurately
        from .nlp import extract_request_details
        for r in reqs:
            ext = extract_request_details(
                db, subject=r.subject, body=r.body, sender_id=r.sender_id,
                sender_name=r.sender_name, department_name=r.department_name,
            )
            r.extracted_json = json.dumps(ext, default=str)
            r.category = ext["category"]
            r.vendor_name = ext["vendor_name"]
            r.vendor_id = ext["vendor_id"]
            r.item_description = ext["item_description"]
            r.quantity = ext["quantity"]
            r.unit_price_inr = ext["unit_price_inr"]
            r.total_amount_inr = ext["total_amount_inr"]
            r.quote_count = ext["quote_count"]
            r.quotes_attached = ext["quotes_attached"]
            r.urgency = ext["urgency"]
            r.urgency_reason = ext["urgency_reason"]
            r.required_date = ext["required_date"]
            r.stores_employee_or_customer_data = ext["stores_employee_or_customer_data"]
            r.has_gst_doc = ext["has_gst_doc"]
            r.has_pan_doc = ext["has_pan_doc"]
            r.has_bank_proof = ext["has_bank_proof"]
            r.justification = ext["justification"]
            r.policy_answer = ext["policy_answer"]
            r.missing_fields_json = json.dumps(ext["missing_fields"])
        db.commit()

        # Second pass: run policy + dynamic workflow + mock execution for every request
        for r in reqs:
            process_request(db, r, force_reextract=False, notify_tools=True)

    return counts
