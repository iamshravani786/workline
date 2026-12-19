from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base
from app.execution import execute_mock_tool
from app.models import (
    Approval,
    Budget,
    BusinessRequest,
    ExecutionLog,
    HistoricalCase,
    ProcessInsight,
    PurchaseOrder,
    User,
)
from app.seed import seed_database
from app.workflow_engine import decide_approval, release_purchase_order


def test_full_kit_import_demo_cases_and_analytics(tmp_path):
    db_file = tmp_path / "int_workline.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = Session()
    settings.mock_tools_mode = "local_log"
    settings.mock_tools_log_path = str(tmp_path / "tools_log.jsonl")

    try:
        counts = seed_database(db, process_inbox=True)
        assert counts["requests"] == 31
        assert db.query(HistoricalCase.case_id).distinct().count() == 300
        assert db.query(HistoricalCase).count() == 2475

        # Case A: R005 blacklisted vendor rejected & Procurement notified
        r005 = db.query(BusinessRequest).filter_by(id="R005").first()
        assert r005.status == "rejected"
        assert db.query(ExecutionLog).filter_by(request_id="R005", tool="notify", status="success").first() is not None

        # Case B: R003 insufficient quotes -> on_hold
        r003 = db.query(BusinessRequest).filter_by(id="R003").first()
        assert r003.status == "on_hold"
        assert r003.quote_count == 1

        # Case D: R011 DataSafe Analytics -> IT security review first
        aps_r011 = db.query(Approval).filter_by(request_id="R011").order_by(Approval.sequence_order).all()
        assert aps_r011[0].approval_type == "it_security"

        # Case E: R009 & R010 split purchase aggregated to 44,000
        r010 = db.query(BusinessRequest).filter_by(id="R010").first()
        assert r010.split_group_amount_inr == 44000.0

        # Case F: R029 server 6,20,000 -> 3 quotes, dept/fin/director + budget exception
        r029 = db.query(BusinessRequest).filter_by(id="R029").first()
        assert r029.total_amount_inr == 620000.0
        assert r029.quote_count == 3

        # Duplicate / Follow-up: R031 -> R001
        r031 = db.query(BusinessRequest).filter_by(id="R031").first()
        assert r031.duplicate_of_id == "R001"

        # Case G: Analytics exact verification
        fin_ins = db.query(ProcessInsight).filter_by(stage="finance_approval").first()
        del_ins = db.query(ProcessInsight).filter_by(stage="delivery").first()
        assert round(fin_ins.avg_wait_hours, 2) == 72.38
        assert round(del_ins.avg_wait_hours, 2) == 75.74
        assert del_ins.is_external is True

        # End-to-end R002 completion (<= 25k, Engineering budget deduction)
        eng_before = db.query(Budget).filter_by(department_name="Engineering").first().remaining_inr
        r002 = db.query(BusinessRequest).filter_by(id="R002").first()
        ap_r002 = db.query(Approval).filter_by(request_id="R002").first()
        approver = db.query(User).filter_by(id=ap_r002.assigned_approver_id).first()
        releaser = db.query(User).filter_by(id="E13").first()
        decide_approval(db, approval_id=ap_r002.id, actor=approver, decision="approve", reason="Approved for dev team")
        po_res = release_purchase_order(db, request_id="R002", actor=releaser, note="PO sent")
        assert po_res["status"] == "released"
        eng_after = db.query(Budget).filter_by(department_name="Engineering").first().remaining_inr
        assert eng_after == eng_before - r002.total_amount_inr

        # Execution failure and retry check
        settings.mock_tools_mode = "simulate_failure"
        fail_log = execute_mock_tool(db, tool="notify", payload={"to": "Test", "text": "Fail test"}, idempotency_key="retry-test-1")
        assert fail_log.status == "failed"
        settings.mock_tools_mode = "local_log"
        ok_log = execute_mock_tool(db, tool="notify", payload={"to": "Test", "text": "Fail test"}, idempotency_key="retry-test-1", allow_retry_failed=True)
        assert ok_log.status == "success"
        assert ok_log.attempt_count == 2
    finally:
        db.close()
        engine.dispose()
