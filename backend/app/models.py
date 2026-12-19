from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Boolean,
    Text,
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from .database import Base


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    head_employee_id = Column(String(20), nullable=True)


class User(Base):
    __tablename__ = "users"

    id = Column(String(20), primary_key=True)  # E01..E18
    name = Column(String(120), nullable=False)
    email = Column(String(160), nullable=False, unique=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    department_name = Column(String(100), nullable=False, index=True)
    role = Column(String(100), nullable=False)
    reports_to = Column(String(20), ForeignKey("users.id"), nullable=True)
    on_leave_from = Column(String(20), nullable=True)  # YYYY-MM-DD
    on_leave_to = Column(String(20), nullable=True)    # YYYY-MM-DD
    delegate_id = Column(String(20), nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)


class Vendor(Base):
    __tablename__ = "vendors"

    id = Column(String(20), primary_key=True)  # V01..V10+
    name = Column(String(160), nullable=False, unique=True, index=True)
    category = Column(String(80), nullable=False)
    status = Column(String(40), nullable=False, index=True)  # approved | blacklisted | pending_onboarding
    note = Column(Text, nullable=True)
    gst_certificate = Column(Boolean, default=False, nullable=False)
    pan_document = Column(Boolean, default=False, nullable=False)
    bank_proof = Column(Boolean, default=False, nullable=False)
    procurement_approved_by = Column(String(20), ForeignKey("users.id"), nullable=True)
    finance_approved_by = Column(String(20), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class Budget(Base):
    __tablename__ = "budgets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    department_name = Column(String(100), nullable=False, index=True)
    fiscal_quarter = Column(String(20), nullable=False, default="2026Q4")
    allocated_inr = Column(Float, nullable=False)
    spent_inr = Column(Float, nullable=False)
    reserved_inr = Column(Float, nullable=False, default=0.0)
    remaining_inr = Column(Float, nullable=False)

    __table_args__ = (
        UniqueConstraint("department_name", "fiscal_quarter", name="uq_budget_dept_quarter"),
    )


class Policy(Base):
    __tablename__ = "policies"

    id = Column(String(20), primary_key=True)  # P01..P10
    code = Column(String(20), unique=True, nullable=False)  # P-01..P-10
    name = Column(String(160), nullable=False)
    file_name = Column(String(120), nullable=False)
    content_md = Column(Text, nullable=False)
    summary = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class BusinessRequest(Base):
    __tablename__ = "requests"

    id = Column(String(30), primary_key=True)  # R001..R031+
    received_at = Column(DateTime, nullable=False, index=True)
    sender_name = Column(String(120), nullable=False)
    sender_id = Column(String(20), ForeignKey("users.id"), nullable=True, index=True)
    department_name = Column(String(100), nullable=False, index=True)
    subject = Column(String(240), nullable=False)
    body = Column(Text, nullable=False)
    category = Column(String(60), nullable=False, default="procurement")
    # statuses: new | clarification_required | pending_review | in_progress | waiting_approval | on_hold | rejected | completed | answered
    status = Column(String(40), nullable=False, default="new", index=True)

    extracted_json = Column(Text, nullable=True)
    missing_fields_json = Column(Text, nullable=True)

    vendor_id = Column(String(20), ForeignKey("vendors.id"), nullable=True)
    vendor_name = Column(String(160), nullable=True)
    item_description = Column(String(240), nullable=True)
    quantity = Column(Integer, nullable=True)
    unit_price_inr = Column(Float, nullable=True)
    total_amount_inr = Column(Float, nullable=True)
    quote_count = Column(Integer, nullable=True)
    quotes_attached = Column(Boolean, default=False, nullable=False)
    single_source_reason = Column(Text, nullable=True)
    urgency = Column(String(30), default="normal", nullable=False)  # normal | urgent
    urgency_reason = Column(Text, nullable=True)
    required_date = Column(String(40), nullable=True)
    stores_employee_or_customer_data = Column(Boolean, default=False, nullable=False)
    has_gst_doc = Column(Boolean, default=False, nullable=False)
    has_pan_doc = Column(Boolean, default=False, nullable=False)
    has_bank_proof = Column(Boolean, default=False, nullable=False)
    justification = Column(Text, nullable=True)
    policy_answer = Column(Text, nullable=True)

    duplicate_of_id = Column(String(30), nullable=True)
    related_request_ids_json = Column(Text, nullable=True)
    split_group_amount_inr = Column(Float, nullable=True)
    is_clarification_needed = Column(Boolean, default=False, nullable=False)
    clarification_note = Column(Text, nullable=True)

    processed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    items = relationship("RequestItem", back_populates="request", cascade="all, delete-orphan")


class RequestItem(Base):
    __tablename__ = "request_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(String(30), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True)
    description = Column(String(240), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price_inr = Column(Float, nullable=True)
    total_price_inr = Column(Float, nullable=True)
    vendor_name = Column(String(160), nullable=True)

    request = relationship("BusinessRequest", back_populates="items")


class PolicyEvaluation(Base):
    __tablename__ = "policy_evaluations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(String(30), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True)
    policy_id = Column(String(20), ForeignKey("policies.id"), nullable=False)
    policy_code = Column(String(20), nullable=False)
    policy_name = Column(String(160), nullable=False)
    # Passed | Failed | Pending | Requires Human Approval | Requires Clarification | Not Applicable
    result = Column(String(40), nullable=False)
    evidence = Column(Text, nullable=False)
    reason = Column(Text, nullable=False)
    required_action = Column(Text, nullable=False)
    responsible_person = Column(String(120), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)


class WorkflowInstance(Base):
    __tablename__ = "workflow_instances"

    id = Column(String(40), primary_key=True)  # WF-R001
    request_id = Column(String(30), ForeignKey("requests.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    workflow_type = Column(String(60), nullable=False)  # procurement | vendor_onboarding | software_subscription | policy_enquiry | clarification | blocked_override
    status = Column(String(40), nullable=False, default="in_progress", index=True)
    current_step_id = Column(String(50), nullable=True)
    sla_days_per_step = Column(Integer, nullable=False, default=2)
    is_urgent = Column(Boolean, default=False, nullable=False)
    summary = Column(Text, nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    steps = relationship("WorkflowStep", back_populates="workflow", cascade="all, delete-orphan", order_by="WorkflowStep.step_order")


class WorkflowStep(Base):
    __tablename__ = "workflow_steps"

    id = Column(String(60), primary_key=True)  # WF-R001-S01
    workflow_id = Column(String(40), ForeignKey("workflow_instances.id", ondelete="CASCADE"), nullable=False, index=True)
    request_id = Column(String(30), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True)
    step_order = Column(Integer, nullable=False)
    step_key = Column(String(60), nullable=False)
    step_name = Column(String(160), nullable=False)
    department_name = Column(String(100), nullable=False, index=True)
    assigned_employee_id = Column(String(20), ForeignKey("users.id"), nullable=True)
    assigned_employee_name = Column(String(120), nullable=True)
    responsible_type = Column(String(20), nullable=False, default="system")  # system | human | vendor
    # pending | ready | in_progress | waiting | completed | blocked | escalated | rejected | skipped
    status = Column(String(30), nullable=False, default="pending", index=True)
    depends_on_json = Column(Text, nullable=False, default="[]")
    policy_ref = Column(String(60), nullable=True)
    required_action = Column(Text, nullable=False)
    reason_for_waiting = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    became_ready_at = Column(DateTime, nullable=True)
    work_started_at = Column(DateTime, nullable=True)
    deadline_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    reminder_sent_at = Column(DateTime, nullable=True)
    escalated_at = Column(DateTime, nullable=True)

    workflow = relationship("WorkflowInstance", back_populates="steps")


class Approval(Base):
    __tablename__ = "approvals"

    id = Column(String(50), primary_key=True)  # APR-R001-01
    request_id = Column(String(30), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True)
    workflow_step_id = Column(String(60), ForeignKey("workflow_steps.id", ondelete="CASCADE"), nullable=False)
    sequence_order = Column(Integer, nullable=False)
    approval_type = Column(String(50), nullable=False)
    original_approver_id = Column(String(20), ForeignKey("users.id"), nullable=True)
    assigned_approver_id = Column(String(20), ForeignKey("users.id"), nullable=True, index=True)
    delegated_from_id = Column(String(20), ForeignKey("users.id"), nullable=True)
    escalated_from_id = Column(String(20), ForeignKey("users.id"), nullable=True)
    # pending | approved | rejected | info_requested | skipped
    status = Column(String(30), nullable=False, default="pending", index=True)
    policy_ref = Column(String(40), nullable=False)
    reason_required = Column(Text, nullable=False)
    decision_reason = Column(Text, nullable=True)
    decided_by_id = Column(String(20), ForeignKey("users.id"), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    deadline_at = Column(DateTime, nullable=True)
    is_human_required = Column(Boolean, default=True, nullable=False)
    is_reminded = Column(Boolean, default=False, nullable=False)
    is_escalated = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(String(30), ForeignKey("requests.id", ondelete="SET NULL"), nullable=True, index=True)
    recipient_id = Column(String(20), ForeignKey("users.id"), nullable=True)
    recipient_name = Column(String(120), nullable=False)
    channel = Column(String(20), nullable=False, default="notify")  # email | notify
    subject = Column(String(240), nullable=True)
    message = Column(Text, nullable=False)
    notification_type = Column(String(40), nullable=False, default="status_change")
    status = Column(String(20), nullable=False, default="pending")  # pending | sent | failed
    error_message = Column(Text, nullable=True)
    execution_log_id = Column(Integer, ForeignKey("execution_logs.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    po_number = Column(String(40), unique=True, nullable=False, index=True)
    request_id = Column(String(30), ForeignKey("requests.id"), unique=True, nullable=False, index=True)
    vendor_id = Column(String(20), ForeignKey("vendors.id"), nullable=True)
    vendor_name = Column(String(160), nullable=False)
    department_name = Column(String(100), nullable=False)
    amount_inr = Column(Float, nullable=False)
    approved_by_ids_json = Column(Text, nullable=False, default="[]")
    released_by_id = Column(String(20), ForeignKey("users.id"), nullable=True)
    released_by_name = Column(String(120), nullable=True)
    status = Column(String(20), nullable=False, default="draft")  # draft | released | failed
    execution_log_id = Column(Integer, ForeignKey("execution_logs.id"), nullable=True)
    released_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_uid = Column(String(40), unique=True, nullable=False)
    request_id = Column(String(30), nullable=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    actor_id = Column(String(40), nullable=True)
    actor_name = Column(String(120), nullable=False)
    actor_type = Column(String(20), nullable=False, default="system")  # system | human
    department_name = Column(String(100), nullable=True, index=True)
    action = Column(String(120), nullable=False)
    policy_ref = Column(String(60), nullable=True, index=True)
    reason = Column(Text, nullable=False)
    previous_status = Column(String(60), nullable=True)
    new_status = Column(String(60), nullable=True)
    execution_result = Column(String(60), nullable=True)
    metadata_json = Column(Text, nullable=True)


class ExecutionLog(Base):
    __tablename__ = "execution_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    idempotency_key = Column(String(160), unique=True, nullable=False, index=True)
    request_id = Column(String(30), nullable=True, index=True)
    workflow_step_id = Column(String(60), nullable=True)
    tool = Column(String(30), nullable=False)  # email | notify | po
    endpoint = Column(String(160), nullable=False)
    payload_json = Column(Text, nullable=False)
    response_json = Column(Text, nullable=True)
    status = Column(String(20), nullable=False)  # success | failed
    error_message = Column(Text, nullable=True)
    attempt_count = Column(Integer, nullable=False, default=1)
    executed_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class HistoricalCase(Base):
    __tablename__ = "historical_cases"

    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(String(20), nullable=False, index=True)
    step = Column(String(60), nullable=False, index=True)
    department = Column(String(80), nullable=False, index=True)
    amount_inr = Column(Float, nullable=False)
    became_ready_at = Column(DateTime, nullable=False)
    work_started_at = Column(DateTime, nullable=False)
    completed_at = Column(DateTime, nullable=False)
    outcome = Column(String(30), nullable=False)
    wait_hours = Column(Float, nullable=False)
    processing_hours = Column(Float, nullable=False)
    is_external = Column(Boolean, nullable=False, default=False)

    __table_args__ = (
        Index("ix_historical_case_step", "case_id", "step"),
    )


class ProcessInsight(Base):
    __tablename__ = "process_insights"

    id = Column(Integer, primary_key=True, autoincrement=True)
    stage = Column(String(60), unique=True, nullable=False)
    observation_count = Column(Integer, nullable=False)
    avg_wait_hours = Column(Float, nullable=False)
    median_wait_hours = Column(Float, nullable=False)
    p90_wait_hours = Column(Float, nullable=False)
    avg_processing_hours = Column(Float, nullable=False)
    is_external = Column(Boolean, nullable=False, default=False)
    department_scope = Column(String(100), nullable=False)
    possible_reason_inference = Column(Text, nullable=False)
    suggested_improvement = Column(Text, nullable=False)
    evidence_summary = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
