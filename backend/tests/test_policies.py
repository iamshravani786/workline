from datetime import datetime
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.calendar_utils import add_working_days
from app.config import settings
from app.database import Base
from app.models import (
    Approval,
    AuditEvent,
    Budget,
    BusinessRequest,
    ExecutionLog,
    HistoricalCase,
    PolicyEvaluation,
    ProcessInsight,
    PurchaseOrder,
    User,
    Vendor,
)
from app.policy_engine import evaluate_request_policies
from app.seed import seed_database
from app.workflow_engine import decide_approval, process_request, release_purchase_order, run_sla_check
from fastapi import HTTPException


@pytest.fixture
def db_session(tmp_path):
    db_file = tmp_path / "test_workline.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    settings.mock_tools_mode = "local_log"
    settings.mock_tools_log_path = str(tmp_path / "tools_log.jsonl")
    seed_database(session, process_inbox=False)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _make_req(session, rid="T001", sender_id="E01", dept="Engineering", vendor_name="TechNova Systems",
              amount=20000, quote_count=None, received_at="2026-11-03T10:00:00", urgency="normal",
              urgency_reason=None, subject="Test item", body="Test body", category="procurement",
              stores_data=False, single_source_reason=None, gst=False, pan=False, bank=False):
    sender = session.query(User).filter_by(id=sender_id).first()
    vendor = session.query(Vendor).filter_by(name=vendor_name).first() if vendor_name else None
    r = BusinessRequest(
        id=rid,
        received_at=datetime.fromisoformat(received_at),
        sender_name=sender.name,
        sender_id=sender.id,
        department_name=dept,
        subject=subject,
        body=body,
        category=category,
        status="new",
        vendor_id=vendor.id if vendor else None,
        vendor_name=vendor_name,
        total_amount_inr=amount,
        quote_count=quote_count,
        urgency=urgency,
        urgency_reason=urgency_reason,
        stores_employee_or_customer_data=stores_data,
        single_source_reason=single_source_reason,
        has_gst_doc=gst,
        has_pan_doc=pan,
        has_bank_proof=bank,
    )
    session.add(r)
    session.commit()
    return r


def test_p01_approval_matrix_boundaries(db_session):
    # <= 25,000 -> line manager
    r1 = _make_req(db_session, rid="T101", amount=25000, received_at="2026-11-03T10:00:00")
    b1 = evaluate_request_policies(db_session, r1)
    assert [a.approval_type for a in b1.approvals] == ["line_manager"]

    # 25,001 to 1,00,000 -> dept head
    r2 = _make_req(db_session, rid="T102", amount=25001, quote_count=2, received_at="2026-11-03T10:00:00")
    b2 = evaluate_request_policies(db_session, r2)
    assert [a.approval_type for a in b2.approvals] == ["dept_head"]

    # 1,00,001 to 5,00,000 -> dept head -> finance head
    r3 = _make_req(db_session, rid="T103", amount=150000, quote_count=2, received_at="2026-11-03T10:00:00")
    b3 = evaluate_request_policies(db_session, r3)
    assert [a.approval_type for a in b3.approvals] == ["dept_head", "finance_head"]

    # > 5,00,000 -> dept head -> finance head -> director (+ budget exception since Engineering remaining=380k)
    r4 = _make_req(db_session, rid="T104", sender_id="E18", dept="IT", amount=500001, quote_count=3, received_at="2026-11-03T10:00:00")
    b4 = evaluate_request_policies(db_session, r4)
    assert [a.approval_type for a in b4.approvals] == ["dept_head", "finance_head", "director"]


def test_p02_quotes_and_exact_50k_ambiguity(db_session):
    # Exact 50,000 MUST require clarification rather than silently inventing a rule
    r_exact = _make_req(db_session, rid="T201", amount=50000, quote_count=0)
    b_exact = evaluate_request_policies(db_session, r_exact)
    p02 = next(c for c in b_exact.checks if c.policy_id == "P02")
    assert p02.result == "Requires Clarification"
    assert b_exact.is_clarification_needed is True

    # Above 50,000 with 1 quote -> Failed / held
    r_low_q = _make_req(db_session, rid="T202", amount=180000, quote_count=1, vendor_name="Karnataka Furniture Works")
    b_low_q = evaluate_request_policies(db_session, r_low_q)
    p02_2 = next(c for c in b_low_q.checks if c.policy_id == "P02")
    assert p02_2.result == "Failed"
    assert b_low_q.is_on_hold is True

    # Single-source reason -> Requires Human Approval by Procurement Head
    r_ss = _make_req(db_session, rid="T203", amount=80000, quote_count=1, single_source_reason="Sole OEM vendor")
    b_ss = evaluate_request_policies(db_session, r_ss)
    p02_3 = next(c for c in b_ss.checks if c.policy_id == "P02")
    assert p02_3.result == "Requires Human Approval"
    assert any(a.approval_type == "procurement_head" for a in b_ss.approvals)


def test_p03_blacklisted_pending_and_security_review(db_session):
    # Blacklisted vendor (R005 style)
    r_blk = _make_req(db_session, rid="T301", vendor_name="Apex IT Traders", amount=60000)
    process_request(db_session, r_blk, notify_tools=True)
    assert r_blk.status == "rejected"
    assert db_session.query(ExecutionLog).filter_by(request_id="T301", tool="notify", status="success").first() is not None

    # Pending onboarding vendor
    r_pend = _make_req(db_session, rid="T302", vendor_name="Shree Ganesh Traders", amount=5000)
    b_pend = evaluate_request_policies(db_session, r_pend)
    assert b_pend.is_on_hold is True
    assert next(c for c in b_pend.checks if c.policy_id == "P03").result == "Failed"

    # Software storing employee data (DataSafe Analytics)
    r_sec = _make_req(db_session, rid="T303", sender_id="E08", dept="IT", vendor_name="DataSafe Analytics", amount=150000, quote_count=2, stores_data=True)
    b_sec = evaluate_request_policies(db_session, r_sec)
    assert b_sec.needs_it_security_review is True
    assert b_sec.approvals[0].approval_type == "it_security"


def test_p04_budget_exception(db_session):
    # Operations remaining budget = 60,000
    r_over = _make_req(db_session, rid="T401", sender_id="E03", dept="Operations", vendor_name="Karnataka Furniture Works", amount=90000, quote_count=2)
    b_over = evaluate_request_policies(db_session, r_over)
    assert b_over.needs_budget_exception is True
    assert any(a.approval_type == "budget_exception" for a in b_over.approvals)


def test_p05_split_purchase_aggregation(db_session):
    r1 = _make_req(db_session, rid="T501", sender_id="E02", dept="Engineering", vendor_name="Karnataka Furniture Works", amount=22000, received_at="2026-11-11T10:00:00")
    r2 = _make_req(db_session, rid="T502", sender_id="E02", dept="Engineering", vendor_name="Karnataka Furniture Works", amount=22000, received_at="2026-11-12T10:00:00")
    b2 = evaluate_request_policies(db_session, r2)
    assert b2.split_group_amount_inr == 44000
    assert "T501" in b2.split_request_ids
    # Escalated from line_manager (<=25k) to dept_head (>25k)
    assert b2.approvals[0].approval_type == "dept_head"


def test_p06_urgent_sla_and_escalation(db_session):
    r_urg = _make_req(db_session, rid="T601", amount=10000, urgency="urgent", urgency_reason="Production line is down", received_at="2026-11-03T10:00:00")
    wf = process_request(db_session, r_urg, notify_tools=True)
    assert wf.sla_days_per_step == 1
    # 3 working days later -> escalation triggered
    res = run_sla_check(db_session, add_working_days(datetime(2026, 11, 3, 10, 0), 3))
    assert res["escalations_triggered"] >= 1


def test_p07_leave_delegation_and_delegate_self_request(db_session):
    # E05 Ms Fernandes is on leave 2026-11-09..2026-11-20 with delegate E16 Shweta Pawar
    r_ok = _make_req(db_session, rid="T701", sender_id="E02", dept="Engineering", amount=30000, received_at="2026-11-12T10:00:00")
    b_ok = evaluate_request_policies(db_session, r_ok)
    assert b_ok.approvals[0].assigned_approver_id == "E16"
    assert b_ok.approvals[0].delegated_from_id == "E05"

    # E16 Shweta requests 30k while E05 on leave -> delegate CANNOT approve own request -> escalates to E12 Director
    r_self = _make_req(db_session, rid="T702", sender_id="E16", dept="Engineering", amount=30000, received_at="2026-11-12T10:00:00")
    b_self = evaluate_request_policies(db_session, r_self)
    assert b_self.approvals[0].assigned_approver_id == "E12"


def test_p08_p09_self_approval_and_po_release_sod(db_session):
    r = _make_req(db_session, rid="T801", sender_id="E01", dept="Engineering", amount=40000, received_at="2026-11-03T10:00:00")
    process_request(db_session, r, notify_tools=True)
    ap = db_session.query(Approval).filter_by(request_id="T801").first()
    requester = db_session.query(User).filter_by(id="E01").first()
    approver = db_session.query(User).filter_by(id=ap.assigned_approver_id).first()
    releaser = db_session.query(User).filter_by(id="E13").first()

    # Self-approval blocked
    with pytest.raises(HTTPException) as exc1:
        decide_approval(db_session, approval_id=ap.id, actor=requester, decision="approve", reason="self")
    assert exc1.value.status_code == 403

    # PO release before approval blocked
    with pytest.raises(HTTPException) as exc2:
        release_purchase_order(db_session, request_id="T801", actor=releaser)
    assert exc2.value.status_code == 409

    # Proper human approval
    decide_approval(db_session, approval_id=ap.id, actor=approver, decision="approve", reason="Approved per P-01")

    # Approver trying to release PO blocked (P-08)
    with pytest.raises(HTTPException) as exc3:
        release_purchase_order(db_session, request_id="T801", actor=approver)
    assert exc3.value.status_code == 403

    # Distinct Procurement Officer releases PO successfully
    res = release_purchase_order(db_session, request_id="T801", actor=releaser, note="Released PO")
    assert res["status"] == "released"

    # Duplicate PO release is idempotent
    res2 = release_purchase_order(db_session, request_id="T801", actor=releaser)
    assert res2["already_released"] is True

    # Audit trail recorded (P-10)
    audits = db_session.query(AuditEvent).filter_by(request_id="T801").all()
    assert len(audits) >= 3


def test_nlp_vendor_extraction_department_and_quote_separation(db_session):
    from app.nlp import extract_request_details

    # Primary user test case
    ext = extract_request_details(
        db_session,
        subject="",
        body="We need 20 SSD for the HR department.\nTotal cost is 70000.\nVendor is Susheela Kumai.",
        sender_id="E01",
    )
    assert ext["category"] == "procurement"
    assert ext["department_name"] == "HR"
    assert ext["vendor_name"] == "Susheela Kumai"
    assert ext["vendor_id"] is None
    assert ext["is_new_vendor"] is True
    assert ext["item_description"] == "20 SSD"
    assert ext["quantity"] == 20
    assert ext["total_amount_inr"] == 70000.0
    assert ext["quote_count"] is None  # Must stay empty until requester submits!
    assert ext["required_quote_count"] == 2  # Policy requirement tracked separately!
    assert ext["urgency"] == "normal"
    assert "vendor_name" not in ext["missing_fields"]
    assert "quotes (2 written quotes required)" in ext["missing_fields"]

    # Variant vendor/supplier phrases
    for phrase in [
        "Vendor is Susheela Kumai",
        "Vendor name is Susheela Kumai",
        "Supplier is Susheela Kumai",
        "Supplier name: Susheela Kumai",
    ]:
        r = extract_request_details(db_session, subject="", body=f"2 printers for 20000. {phrase}.", sender_id="E01")
        assert r["vendor_name"] == "Susheela Kumai", f"Failed on: {phrase}"
        assert r["quantity"] == 2

    # Known vendor matched via "Vendor is ..." populates vendor_id
    known = extract_request_details(db_session, subject="", body="Need 20 SSDs for 60000. Vendor is TechNova Systems.", sender_id="E01")
    assert known["vendor_name"] == "TechNova Systems"
    assert known["vendor_id"] == "V02"
    assert known["is_new_vendor"] is False


def test_budget_gate_and_strict_authorization_order(db_session):
    """
    Regression test for R033-style over-budget request:
    - Operations remaining budget = 60,000; request = 90,000 (shortfall 30,000).
    - With 2 quotes attached and approved vendor QuickFix Electricals:
      1. budget_check step starts 'blocked'.
      2. budget_exception (Lakshmi Iyer, E11) is Approval #1 and is 'waiting'.
      3. dept_head (Arjun Mehta, E12 because E06 is requester) is Approval #2 and is 'pending'.
      4. Arjun Mehta CANNOT approve dept_head first (out of sequence / blocked by budget gate).
      5. Arjun Mehta CANNOT override Lakshmi Iyer's Finance Head budget exception (P-04).
      6. PO release is blocked while budget_check is blocked.
      7. After Lakshmi Iyer approves budget_exception:
         - budget_check flips to 'completed' with resolution note.
         - P-04 evaluation updates to 'Passed' with exception evidence.
         - dept_head unlocks to 'waiting' for Arjun Mehta.
      8. After Arjun Mehta approves dept_head:
         - wf.status becomes 'ready_for_po' and Divya Bhat (E13) can release the PO.
    """
    from app.models import WorkflowStep, WorkflowInstance

    r = _make_req(
        db_session,
        rid="T900",
        sender_id="E06",
        dept="Operations",
        vendor_name="QuickFix Electricals",
        amount=90000,
        quote_count=2,
        urgency="urgent",
        urgency_reason="Production line is down",
        received_at="2026-12-19T09:00:00",
        subject="90000 spare parts urgent",
        body="Spare parts for packing line, 90000 from QuickFix Electricals. 2 quotes. Urgent, line is down.",
    )
    wf = process_request(db_session, r, notify_tools=True)
    aps = db_session.query(Approval).filter_by(request_id="T900").order_by(Approval.sequence_order).all()
    assert [a.approval_type for a in aps] == ["budget_exception", "dept_head"]
    assert aps[0].assigned_approver_id == "E11"  # Lakshmi Iyer
    assert aps[1].assigned_approver_id == "E12"  # Arjun Mehta (P-08 self-approval escalation)

    budget_step = db_session.query(WorkflowStep).filter_by(request_id="T900", step_key="budget_check").first()
    dept_step = db_session.query(WorkflowStep).filter_by(request_id="T900", step_key="dept_head").first()
    exc_step = db_session.query(WorkflowStep).filter_by(request_id="T900", step_key="budget_exception").first()
    assert budget_step.status == "blocked"
    assert exc_step.status == "waiting"
    assert dept_step.status == "pending"

    lakshmi = db_session.query(User).filter_by(id="E11").first()
    arjun = db_session.query(User).filter_by(id="E12").first()
    divya = db_session.query(User).filter_by(id="E13").first()

    # Arjun cannot approve dept_head before budget exception clears
    with pytest.raises(HTTPException) as exc_seq:
        decide_approval(db_session, approval_id=aps[1].id, actor=arjun, decision="approve", reason="trying early")
    assert exc_seq.value.status_code == 409

    # Arjun cannot override Lakshmi's Finance Head budget exception (no blanket Director override)
    with pytest.raises(HTTPException) as exc_auth:
        decide_approval(db_session, approval_id=aps[0].id, actor=arjun, decision="approve", reason="override attempt")
    assert exc_auth.value.status_code == 403

    # PO release blocked
    with pytest.raises(HTTPException) as exc_po:
        release_purchase_order(db_session, request_id="T900", actor=divya)
    assert exc_po.value.status_code == 409

    # Lakshmi approves written budget exception -> clears budget_check gate!
    decide_approval(db_session, approval_id=aps[0].id, actor=lakshmi, decision="approve", reason="Approved 30k Q4 emergency reallocation")
    db_session.refresh(budget_step)
    db_session.refresh(dept_step)
    assert budget_step.status == "completed"
    assert "Lakshmi Iyer" in (budget_step.notes or "")
    assert dept_step.status == "waiting"
    p04_ev = db_session.query(PolicyEvaluation).filter_by(request_id="T900", policy_id="P04").first()
    assert p04_ev.result == "Passed"

    # Now Arjun approves dept_head -> ready_for_po
    decide_approval(db_session, approval_id=aps[1].id, actor=arjun, decision="approve", reason="Operations line outage approved")
    db_session.refresh(wf)
    assert wf.status == "ready_for_po"

    # Divya releases PO successfully (distinct from approvers)
    res = release_purchase_order(db_session, request_id="T900", actor=divya, note="PO released after exception + approval")
    assert res["status"] == "released"


def test_missing_quotes_blocks_budget_exception_and_approvals(db_session):
    """If P-02 quote check is blocked, budget_check & approvals must stay strictly 'pending'."""
    from app.models import WorkflowStep

    r = _make_req(
        db_session,
        rid="T901",
        sender_id="E06",
        dept="Operations",
        vendor_name="QuickFix Electricals",
        amount=90000,
        quote_count=None,  # Missing required 2 quotes!
        received_at="2026-12-19T09:00:00",
    )
    process_request(db_session, r, notify_tools=True)
    assert r.status == "on_hold"
    q_step = db_session.query(WorkflowStep).filter_by(request_id="T901", step_key="quote_verification").first()
    b_step = db_session.query(WorkflowStep).filter_by(request_id="T901", step_key="budget_check").first()
    exc_step = db_session.query(WorkflowStep).filter_by(request_id="T901", step_key="budget_exception").first()
    assert q_step.status == "blocked"
    assert b_step.status == "pending"  # Must NOT jump ahead!
    assert exc_step.status == "pending"

    lakshmi = db_session.query(User).filter_by(id="E11").first()
    ap_exc = db_session.query(Approval).filter_by(request_id="T901", approval_type="budget_exception").first()
    with pytest.raises(HTTPException) as exc:
        decide_approval(db_session, approval_id=ap_exc.id, actor=lakshmi, decision="approve", reason="premature")
    assert exc.value.status_code == 409


