import json
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from fastapi import HTTPException
from sqlalchemy.orm import Session
from .calendar_utils import add_working_days, working_days_between
from .execution import execute_mock_tool, record_audit_event, send_notification
from .models import (
    Approval,
    Budget,
    BusinessRequest,
    PurchaseOrder,
    User,
    Vendor,
    WorkflowInstance,
    WorkflowStep,
)
from .nlp import answer_policy_question, detect_duplicate_or_related, extract_request_details
from .policy_engine import ApprovalAssignment, evaluate_request_policies


def _user_map(db: Session) -> Dict[str, User]:
    return {u.id: u for u in db.query(User).all()}


def _find_role_user(users: List[User], role_sub: str) -> Optional[User]:
    for u in users:
        if role_sub.lower() in u.role.lower():
            return u
    return None


def _recalculate_po_releaser(users: List[User], approver_ids: set, requester_id: Optional[str]) -> Optional[User]:
    """
    Pick a Procurement employee distinct from purchase approvers (P-08).
    Prefer Divya Bhat (E13 Procurement Officer) unless conflicted.
    """
    procurement = [u for u in users if u.department_name == "Procurement"]
    for u in procurement:
        if u.id not in approver_ids and u.id != requester_id:
            return u
    for u in users:
        if u.id not in approver_ids and u.id != requester_id and u.department_name in {"Operations", "Admin"}:
            return u
    return None


def process_request(
    db: Session,
    req: BusinessRequest,
    *,
    actor: Optional[User] = None,
    force_reextract: bool = False,
    notify_tools: bool = True,
) -> WorkflowInstance:
    """
    Full processing pipeline for a business request:
      1. Extract structured fields (if needed) without inventing missing data.
      2. Detect duplicate / related requests.
      3. Evaluate all 10 policies (P-01 to P-10).
      4. Dynamically generate WorkflowInstance, WorkflowSteps, and Approvals.
      5. Execute permitted immediate notifications (e.g., blacklist alert to Procurement).
      6. Record append-only audit trail.
    """
    now = req.received_at or datetime.utcnow()
    prev_status = req.status
    users = db.query(User).all()
    users_by_id = {u.id: u for u in users}
    procurement_officer = _find_role_user(users, "Procurement Officer")
    procurement_head = _find_role_user(users, "Procurement Head")
    finance_head = _find_role_user(users, "Finance Head")

    # 1. Extraction
    if force_reextract or not req.extracted_json:
        extracted = extract_request_details(
            db,
            subject=req.subject,
            body=req.body,
            sender_id=req.sender_id,
            sender_name=req.sender_name,
            department_name=req.department_name if req.department_name != "Unknown" else None,
        )
        req.extracted_json = json.dumps(extracted, default=str)
        if not req.category or req.category == "procurement":
            req.category = extracted["category"]
        if (not req.department_name or req.department_name == "Unknown") and extracted["department_name"]:
            req.department_name = extracted["department_name"]
        if req.vendor_name is None and extracted["vendor_name"]:
            req.vendor_name = extracted["vendor_name"]
            req.vendor_id = extracted["vendor_id"]
        if req.item_description is None and extracted["item_description"]:
            req.item_description = extracted["item_description"]
        if req.quantity is None and extracted["quantity"] is not None:
            req.quantity = extracted["quantity"]
        if req.unit_price_inr is None and extracted["unit_price_inr"] is not None:
            req.unit_price_inr = extracted["unit_price_inr"]
        if req.total_amount_inr is None and extracted["total_amount_inr"] is not None:
            req.total_amount_inr = extracted["total_amount_inr"]
        if req.quote_count is None and extracted["quote_count"] is not None:
            req.quote_count = extracted["quote_count"]
        if not req.quotes_attached and extracted["quotes_attached"]:
            req.quotes_attached = True
        if req.urgency == "normal" and extracted["urgency"] == "urgent":
            req.urgency = "urgent"
            req.urgency_reason = req.urgency_reason or extracted["urgency_reason"]
        if req.required_date is None and extracted["required_date"]:
            req.required_date = extracted["required_date"]
        if not req.stores_employee_or_customer_data and extracted["stores_employee_or_customer_data"]:
            req.stores_employee_or_customer_data = True
        if not req.has_gst_doc and extracted["has_gst_doc"]:
            req.has_gst_doc = True
        if not req.has_pan_doc and extracted["has_pan_doc"]:
            req.has_pan_doc = True
        if not req.has_bank_proof and extracted["has_bank_proof"]:
            req.has_bank_proof = True
        if req.justification is None and extracted["justification"]:
            req.justification = extracted["justification"]
        if req.category == "policy_enquiry" and not req.policy_answer:
            req.policy_answer = extracted["policy_answer"] or answer_policy_question(db, f"{req.subject} {req.body}")
        req.missing_fields_json = json.dumps(extracted["missing_fields"])

    # 2. Duplicate & related request detection
    dup_of, related_ids = detect_duplicate_or_related(
        db,
        request_id=req.id,
        sender_id=req.sender_id,
        department_name=req.department_name,
        subject=req.subject,
        body=req.body,
        vendor_name=req.vendor_name,
        received_at=req.received_at,
    )
    req.duplicate_of_id = dup_of
    if dup_of and not req.item_description:
        req.item_description = req.subject

    # 3. Evaluate all 10 policies
    bundle = evaluate_request_policies(db, req)

    # Merge split-purchase IDs into related_request_ids
    merged_related = list(dict.fromkeys(related_ids + bundle.split_request_ids))
    req.related_request_ids_json = json.dumps(merged_related)
    req.split_group_amount_inr = bundle.split_group_amount_inr

    # 4. Safe re-processing: clear previous unfinished workflow for this request if no PO released
    existing_po = db.query(PurchaseOrder).filter(PurchaseOrder.request_id == req.id, PurchaseOrder.status == "released").first()
    if existing_po:
        raise HTTPException(status_code=409, detail="Cannot reprocess a request whose Purchase Order has already been released.")

    existing_wf = db.query(WorkflowInstance).filter(WorkflowInstance.request_id == req.id).first()
    if existing_wf:
        # Remove old approvals & workflow steps cleanly inside the transaction
        db.query(Approval).filter(Approval.request_id == req.id).delete()
        db.query(WorkflowStep).filter(WorkflowStep.request_id == req.id).delete()
        db.delete(existing_wf)
        db.flush()

    wf_id = f"WF-{req.id}"
    wf = WorkflowInstance(
        id=wf_id,
        request_id=req.id,
        workflow_type=bundle.workflow_type,
        status="in_progress",
        sla_days_per_step=bundle.sla_days_per_step,
        is_urgent=bundle.is_urgent_valid,
        started_at=now,
    )
    db.add(wf)
    db.flush()

    steps_to_create: List[WorkflowStep] = []
    step_counter = 1

    def add_step(
        *,
        key: str,
        name: str,
        department: str,
        assigned_user: Optional[User] = None,
        responsible_type: str = "system",
        status: str = "pending",
        depends_on: Optional[List[str]] = None,
        policy_ref: Optional[str] = None,
        required_action: str,
        reason_for_waiting: Optional[str] = None,
        deadline_days: Optional[int] = None,
    ) -> WorkflowStep:
        nonlocal step_counter
        sid = f"{wf_id}-S{step_counter:02d}"
        step_counter += 1
        completed_at = now if status == "completed" else None
        became_ready_at = now if status in {"ready", "in_progress", "waiting", "completed", "blocked"} else None
        deadline_at = add_working_days(now, deadline_days) if deadline_days else None
        st = WorkflowStep(
            id=sid,
            workflow_id=wf_id,
            request_id=req.id,
            step_order=step_counter - 1,
            step_key=key,
            step_name=name,
            department_name=department,
            assigned_employee_id=assigned_user.id if assigned_user else None,
            assigned_employee_name=assigned_user.name if assigned_user else None,
            responsible_type=responsible_type,
            status=status,
            depends_on_json=json.dumps(depends_on or []),
            policy_ref=policy_ref,
            required_action=required_action,
            reason_for_waiting=reason_for_waiting,
            created_at=now,
            became_ready_at=became_ready_at,
            work_started_at=now if status == "completed" else None,
            deadline_at=deadline_at,
            completed_at=completed_at,
        )
        steps_to_create.append(st)
        return st

    # Step 1 & 2: always present
    s1 = add_step(
        key="request_received",
        name="Request Received",
        department=req.department_name,
        assigned_user=users_by_id.get(req.sender_id),
        responsible_type="system",
        status="completed",
        policy_ref="P-10",
        required_action="Capture incoming business request and sender metadata.",
    )
    s2 = add_step(
        key="intent_extraction",
        name="Intent & Data Extraction",
        department="Operations",
        responsible_type="system",
        status="completed",
        depends_on=[s1.id],
        policy_ref="P-10",
        required_action="Extract category, item, vendor, amount, urgency, and quote counts.",
    )

    approvals_to_create: List[Approval] = []
    checks_by_id = {c.policy_id: c for c in bundle.checks}

    # --- Branch A: Policy Enquiry ---
    if bundle.workflow_type == "policy_enquiry":
        s3 = add_step(
            key="policy_lookup",
            name="Policy Document Lookup",
            department="Procurement",
            responsible_type="system",
            status="completed",
            depends_on=[s2.id],
            policy_ref="P-01..P-10",
            required_action="Retrieve authoritative policy answer from Meridian policy documents.",
        )
        add_step(
            key="requester_notification",
            name="Answer Sent to Requester",
            department=req.department_name,
            assigned_user=users_by_id.get(req.sender_id),
            responsible_type="system",
            status="completed",
            depends_on=[s3.id],
            policy_ref="P-06, P-10",
            required_action="Deliver grounded policy answer to requester.",
        )
        req.status = "answered"
        wf.status = "completed"
        wf.completed_at = now
        wf.summary = "Policy enquiry answered directly from policy documents."
        if notify_tools:
            send_notification(
                db,
                request_id=req.id,
                recipient_id=req.sender_id,
                recipient_name=req.sender_name,
                channel="email",
                subject=f"Policy Answer: {req.subject}",
                message=req.policy_answer or "See policy documentation.",
                notification_type="policy_answer",
                idempotency_key=f"policy-answer-{req.id}",
            )

    # --- Branch B: Follow-up / Duplicate ---
    elif req.category == "follow_up" and req.duplicate_of_id:
        add_step(
            key="duplicate_review",
            name="Duplicate / Follow-Up Inspection",
            department=req.department_name,
            assigned_user=users_by_id.get(req.sender_id),
            responsible_type="human",
            status="waiting",
            depends_on=[s2.id],
            policy_ref="P-10",
            required_action=f"Inspect linked request {req.duplicate_of_id} and reply with status update.",
            reason_for_waiting=f"Detected as a follow-up/duplicate of {req.duplicate_of_id}.",
            deadline_days=bundle.sla_days_per_step,
        )
        req.status = "clarification_required"
        req.is_clarification_needed = True
        req.clarification_note = f"Linked to existing request {req.duplicate_of_id}."
        wf.status = "waiting"
        wf.summary = f"Flagged as follow-up/duplicate of {req.duplicate_of_id}."

    # --- Branch C: Rejected (Blacklisted vendor or override attempt) ---
    elif bundle.is_rejected:
        s3 = add_step(
            key="vendor_verification",
            name="Vendor Verification (Blacklisted)",
            department="Procurement",
            assigned_user=procurement_head,
            responsible_type="system",
            status="rejected",
            depends_on=[s2.id],
            policy_ref="P-03",
            required_action="Reject blacklisted vendor per P-03.",
            reason_for_waiting=bundle.rejection_reason,
        )
        s4 = add_step(
            key="procurement_notification",
            name="Procurement Blacklist Alert",
            department="Procurement",
            assigned_user=procurement_head,
            responsible_type="system",
            status="completed" if notify_tools else "pending",
            depends_on=[s3.id],
            policy_ref="P-03, P-10",
            required_action="Notify Procurement Head of blacklisted vendor request.",
        )
        add_step(
            key="requester_notification",
            name="Rejection Notification to Requester",
            department=req.department_name,
            assigned_user=users_by_id.get(req.sender_id),
            responsible_type="system",
            status="completed" if notify_tools else "pending",
            depends_on=[s4.id],
            policy_ref="P-06, P-10",
            required_action="Notify requester of rejection reason and P-03 policy reference.",
        )
        req.status = "rejected"
        wf.status = "rejected"
        wf.completed_at = now
        wf.summary = bundle.rejection_reason
        if notify_tools and bundle.notify_procurement_blacklist:
            send_notification(
                db,
                request_id=req.id,
                recipient_id=procurement_head.id if procurement_head else None,
                recipient_name=procurement_head.name if procurement_head else "Procurement Head",
                channel="notify",
                message=f"[{req.id}] Blacklisted vendor alert (P-03): {req.sender_name} requested {req.vendor_name}. Request automatically rejected.",
                notification_type="blacklist_alert",
                idempotency_key=f"blacklist-proc-{req.id}",
                workflow_step_id=s4.id,
            )
            send_notification(
                db,
                request_id=req.id,
                recipient_id=req.sender_id,
                recipient_name=req.sender_name,
                channel="email",
                subject=f"[{req.id}] Request Rejected — Policy P-03 (Vendor Rules)",
                message=f"Your request '{req.subject}' was rejected. Reason: {bundle.rejection_reason}",
                notification_type="rejection",
                idempotency_key=f"reject-req-{req.id}",
            )

    # --- Branch D: Vendor Onboarding ---
    elif bundle.workflow_type == "vendor_onboarding":
        p03_check = checks_by_id.get("P03")
        docs_ok = not bundle.is_clarification_needed
        s3 = add_step(
            key="document_verification",
            name="Vendor Document Check (GST, PAN, Bank Proof)",
            department="Procurement",
            assigned_user=procurement_officer,
            responsible_type="human" if not docs_ok else "system",
            status="completed" if docs_ok else "blocked",
            depends_on=[s2.id],
            policy_ref="P-03",
            required_action=p03_check.required_action if p03_check else "Verify GST, PAN, and bank proof.",
            reason_for_waiting=None if docs_ok else (p03_check.evidence if p03_check else "Missing onboarding documents."),
        )
        prev_id = s3.id
        if docs_ok and bundle.approvals:
            for idx, assign in enumerate(bundle.approvals):
                assigned_u = users_by_id.get(assign.assigned_approver_id)
                st_status = "waiting" if idx == 0 else "pending"
                step_obj = add_step(
                    key=assign.approval_type,
                    name="Procurement Onboarding Approval" if assign.approval_type == "vendor_onboarding_proc" else "Finance Onboarding Approval",
                    department="Procurement" if assign.approval_type == "vendor_onboarding_proc" else "Finance",
                    assigned_user=assigned_u,
                    responsible_type="human",
                    status=st_status,
                    depends_on=[prev_id],
                    policy_ref=assign.policy_ref,
                    required_action=assign.reason_required,
                    reason_for_waiting="Awaiting named human approval." if st_status == "waiting" else "Waiting for prerequisite approval.",
                    deadline_days=bundle.sla_days_per_step,
                )
                approvals_to_create.append(Approval(
                    id=f"APR-{req.id}-{assign.sequence_order:02d}",
                    request_id=req.id,
                    workflow_step_id=step_obj.id,
                    sequence_order=assign.sequence_order,
                    approval_type=assign.approval_type,
                    original_approver_id=assign.original_approver_id,
                    assigned_approver_id=assign.assigned_approver_id,
                    delegated_from_id=assign.delegated_from_id,
                    escalated_from_id=assign.escalated_from_id,
                    status="pending",
                    policy_ref=assign.policy_ref,
                    reason_required=assign.reason_required,
                    deadline_at=step_obj.deadline_at,
                    is_human_required=True,
                ))
                prev_id = step_obj.id

            add_step(
                key="vendor_activated",
                name="Vendor Approved in Directory",
                department="Procurement",
                assigned_user=procurement_officer,
                responsible_type="system",
                status="pending",
                depends_on=[prev_id],
                policy_ref="P-03, P-10",
                required_action="Add vendor to approved vendor directory after both approvals.",
            )
            req.status = "waiting_approval"
            wf.status = "waiting_approval"
            wf.summary = f"Vendor onboarding for {req.vendor_name} awaiting Procurement & Finance approvals."
        else:
            req.status = "clarification_required"
            req.is_clarification_needed = True
            req.clarification_note = p03_check.evidence if p03_check else "Missing GST, PAN, or bank proof."
            wf.status = "blocked"
            wf.summary = f"Vendor onboarding held pending missing documents for {req.vendor_name or 'vendor'}."

    # --- Branch E: Standard Procurement / Software / Maintenance / HR ---
    else:
        p02_c = checks_by_id.get("P02")
        p03_c = checks_by_id.get("P03")
        p04_c = checks_by_id.get("P04")
        p05_c = checks_by_id.get("P05")

        # Strict sequential prerequisite gating:
        # Once ANY upstream gate fails/blocks, every subsequent step stays 'pending' (NEVER 'completed').
        val_blocked = bool((p05_c and p05_c.result == "Failed") or bundle.is_clarification_needed)
        vendor_blocked = bool(p03_c and p03_c.result in {"Failed", "Requires Clarification"})
        budget_clarify = bool(p04_c and p04_c.result == "Requires Clarification")
        budget_blocked = bool(p04_c and p04_c.result == "Requires Human Approval")  # P-04 shortfall
        quote_blocked = bool(p02_c and p02_c.result in {"Failed", "Requires Clarification"})

        # Step 3: Request & Split-Purchase Check (P-05)
        s_val = add_step(
            key="request_validation",
            name="Request & Split-Purchase Check",
            department="Procurement",
            assigned_user=procurement_officer,
            responsible_type="system",
            status="blocked" if (p05_c and p05_c.result == "Failed") else ("waiting" if bundle.is_clarification_needed else "completed"),
            depends_on=[s2.id],
            policy_ref="P-05, P-10",
            required_action=p05_c.required_action if p05_c else "Validate extracted fields and split-purchase rules.",
            reason_for_waiting=(p05_c.evidence if p05_c and p05_c.result == "Failed" else ("Missing critical fields or exact ₹50,000 policy clarification required." if bundle.is_clarification_needed else None)),
        )
        upstream_halted = bool(s_val.status in {"blocked", "waiting"})

        # Step 4: Vendor Verification (P-03)
        s_vendor = add_step(
            key="vendor_verification",
            name="Vendor Verification",
            department="Procurement",
            assigned_user=procurement_head if vendor_blocked else procurement_officer,
            responsible_type="human" if vendor_blocked else "system",
            status="pending" if upstream_halted else ("blocked" if vendor_blocked else "completed"),
            depends_on=[s_val.id],
            policy_ref="P-03",
            required_action=p03_c.required_action if p03_c else "Verify vendor status.",
            reason_for_waiting=(
                "Waiting for upstream Request & Split-Purchase Check to clear."
                if upstream_halted
                else (p03_c.evidence if vendor_blocked and p03_c else None)
            ),
        )
        upstream_halted = upstream_halted or bool(s_vendor.status in {"blocked", "waiting"})

        # Step 5: Quote Collection & Verification (P-02)
        s_quote = add_step(
            key="quote_verification",
            name="Quote Collection & Verification",
            department="Procurement",
            assigned_user=procurement_officer if quote_blocked else None,
            responsible_type="human" if quote_blocked else "system",
            status="pending" if upstream_halted else ("blocked" if quote_blocked else "completed"),
            depends_on=[s_vendor.id],
            policy_ref="P-02",
            required_action=p02_c.required_action if p02_c else "Verify required written quotes.",
            reason_for_waiting=(
                "Waiting for upstream verification step to clear."
                if upstream_halted
                else (p02_c.evidence if quote_blocked and p02_c else None)
            ),
            deadline_days=bundle.sla_days_per_step if (not upstream_halted and quote_blocked) else None,
        )
        upstream_halted = upstream_halted or bool(s_quote.status in {"blocked", "waiting"})

        # Step 6: Department Budget Verification (P-04)
        # Note: When budget is exceeded and all earlier checks (P-05, P-03, P-02) are clear,
        # s_budget stays 'blocked' and ONLY the Finance Head 'budget_exception' step is unlocked ('waiting').
        budget_step_status = (
            "pending" if upstream_halted
            else ("waiting" if budget_clarify else ("blocked" if budget_blocked else "completed"))
        )
        s_budget = add_step(
            key="budget_check",
            name="Department Budget Verification",
            department="Finance",
            assigned_user=finance_head if (budget_blocked or budget_clarify) else users_by_id.get("E10"),
            responsible_type="human" if budget_blocked else "system",
            status=budget_step_status,
            depends_on=[s_quote.id],
            policy_ref="P-04",
            required_action=p04_c.required_action if p04_c else "Check remaining quarterly budget.",
            reason_for_waiting=(
                "Waiting for upstream verification step to clear."
                if upstream_halted
                else (p04_c.evidence if budget_step_status != "completed" and p04_c else None)
            ),
        )

        prereq_id = s_budget.id
        # Hard prerequisite check: NO purchase approval unlocks while P-05, P-03, P-02, or clarification is blocked.
        hard_gates_clear = not (val_blocked or vendor_blocked or quote_blocked or budget_clarify)
        approver_ids = {a.assigned_approver_id for a in bundle.approvals if a.assigned_approver_id}

        # Dynamic approval steps (sequential!)
        step_labels = {
            "budget_exception": ("Finance Budget Exception Approval", "Finance"),
            "it_security": ("IT Security Review", "IT"),
            "procurement_head": ("Single-Source Approval (Procurement Head)", "Procurement"),
            "line_manager": ("Line Manager Approval", req.department_name),
            "dept_head": ("Department Head Approval", req.department_name),
            "finance_head": ("Finance Head Approval", "Finance"),
            "director": ("Director Approval", "Management"),
        }

        for idx, assign in enumerate(bundle.approvals):
            assigned_u = users_by_id.get(assign.assigned_approver_id)
            label, dept = step_labels.get(assign.approval_type, (assign.approval_type.replace("_", " ").title(), req.department_name))
            # Only the VERY FIRST step may be 'waiting' — and ONLY when hard gates are clear.
            # When budget is exceeded, step #1 IS 'budget_exception', so Finance Head sees it immediately
            # while ALL other approvals remain strictly 'pending'!
            can_unlock = (idx == 0 and hard_gates_clear and (not budget_blocked or assign.approval_type == "budget_exception"))
            st_status = "waiting" if can_unlock else "pending"
            waiting_msg = (
                "Awaiting named human approval."
                if st_status == "waiting"
                else (
                    "Blocked until Finance Head approves the written budget exception (P-04)."
                    if (hard_gates_clear and budget_blocked and assign.approval_type != "budget_exception")
                    else (
                        "Blocked by upstream missing quote, vendor, split-purchase, or clarification gate."
                        if not hard_gates_clear
                        else "Waiting for prerequisite approval."
                    )
                )
            )
            step_obj = add_step(
                key=assign.approval_type,
                name=label,
                department=dept,
                assigned_user=assigned_u,
                responsible_type="human",
                status=st_status,
                depends_on=[prereq_id],
                policy_ref=assign.policy_ref,
                required_action=assign.reason_required,
                reason_for_waiting=waiting_msg,
                deadline_days=bundle.sla_days_per_step if can_unlock else None,
            )
            approvals_to_create.append(Approval(
                id=f"APR-{req.id}-{assign.sequence_order:02d}",
                request_id=req.id,
                workflow_step_id=step_obj.id,
                sequence_order=assign.sequence_order,
                approval_type=assign.approval_type,
                original_approver_id=assign.original_approver_id,
                assigned_approver_id=assign.assigned_approver_id,
                delegated_from_id=assign.delegated_from_id,
                escalated_from_id=assign.escalated_from_id,
                status="pending",
                policy_ref=assign.policy_ref,
                reason_required=assign.reason_required,
                deadline_at=step_obj.deadline_at,
                is_human_required=True,
            ))
            prereq_id = step_obj.id

        # Procurement PO release step (distinct releaser per P-08!)
        po_releaser = _recalculate_po_releaser(users, approver_ids, req.sender_id)
        s_po = add_step(
            key="po_release",
            name="Purchase Order Release",
            department="Procurement",
            assigned_user=po_releaser,
            responsible_type="human",
            status="pending",
            depends_on=[prereq_id],
            policy_ref="P-01, P-08, P-09",
            required_action="Release Purchase Order via mock tool POST /po after all approvals. Releaser must differ from purchase approvers.",
            reason_for_waiting="Awaiting completion of all mandatory human approvals.",
        )

        # Completion & requester notification step
        add_step(
            key="completion",
            name="Requester Notification & Closure",
            department=req.department_name,
            assigned_user=users_by_id.get(req.sender_id),
            responsible_type="system",
            status="pending",
            depends_on=[s_po.id],
            policy_ref="P-06, P-10",
            required_action="Notify requester of PO release and close request.",
        )

        split_blocked = bool(p05_c and p05_c.result == "Failed")
        # Determine overall request status accurately
        if bundle.is_clarification_needed:
            req.status = "clarification_required"
            req.is_clarification_needed = True
            wf.status = "waiting"
            wf.summary = "Request requires clarification before entering approval queue."
        elif bundle.is_on_hold or split_blocked:
            req.status = "on_hold"
            wf.status = "blocked"
            hold_reasons = []
            if split_blocked and p05_c:
                hold_reasons.append(f"P-05 Split-Purchase Review: {p05_c.evidence}")
            if vendor_blocked and p03_c:
                hold_reasons.append(p03_c.evidence)
            if quote_blocked and p02_c:
                hold_reasons.append(p02_c.evidence)
            wf.summary = "On hold: " + " | ".join(hold_reasons) if hold_reasons else "Held pending policy requirements."
        elif approvals_to_create:
            req.status = "waiting_approval"
            wf.status = "waiting_approval"
            if budget_blocked:
                wf.summary = f"Awaiting written Finance Head budget exception (P-04) before {len(approvals_to_create) - 1} remaining approval(s) can proceed."
            else:
                wf.summary = f"Routed through {len(approvals_to_create)} sequential human approval step(s)."
        else:
            req.status = "in_progress"
            wf.status = "in_progress"
            wf.summary = "Workflow active."

        # Create draft PO record only if vendor is approved & amount known
        vendor_obj = db.query(Vendor).filter(Vendor.id == req.vendor_id).first() if req.vendor_id else None
        if vendor_obj and vendor_obj.status == "approved" and req.total_amount_inr:
            existing_draft = db.query(PurchaseOrder).filter(PurchaseOrder.request_id == req.id).first()
            if not existing_draft:
                db.add(PurchaseOrder(
                    po_number=f"PO-2026-{req.id}",
                    request_id=req.id,
                    vendor_id=vendor_obj.id,
                    vendor_name=vendor_obj.name,
                    department_name=req.department_name,
                    amount_inr=req.total_amount_inr,
                    status="draft",
                ))

        # Send stage-change notification to requester & first approver
        if notify_tools:
            if bundle.split_request_ids:
                send_notification(
                    db,
                    request_id=req.id,
                    recipient_id=procurement_head.id if procurement_head else None,
                    recipient_name=procurement_head.name if procurement_head else "Procurement Head",
                    channel="notify",
                    message=f"[{req.id}] Split-purchase alert (P-05): Combined with {', '.join(bundle.split_request_ids)} = ₹{int(bundle.split_group_amount_inr or 0):,} ({req.department_name} / {req.vendor_name}).",
                    notification_type="split_purchase_alert",
                    idempotency_key=f"split-{req.id}",
                )
            if req.status == "waiting_approval" and approvals_to_create:
                first = approvals_to_create[0]
                approver_u = users_by_id.get(first.assigned_approver_id)
                if approver_u:
                    send_notification(
                        db,
                        request_id=req.id,
                        recipient_id=approver_u.id,
                        recipient_name=approver_u.name,
                        channel="notify",
                        message=f"[{req.id}] Approval required ({first.policy_ref}): {req.subject}. {first.reason_required}",
                        notification_type="approval_requested",
                        idempotency_key=f"apr-req-{first.id}",
                        workflow_step_id=first.workflow_step_id,
                    )
            if req.status == "on_hold":
                send_notification(
                    db,
                    request_id=req.id,
                    recipient_id=req.sender_id,
                    recipient_name=req.sender_name,
                    channel="email",
                    subject=f"[{req.id}] Request On Hold — Action Required",
                    message=wf.summary or "Your request is on hold pending policy compliance.",
                    notification_type="status_change",
                    idempotency_key=f"hold-{req.id}",
                )

    for st in steps_to_create:
        db.add(st)
    db.flush()

    for ap in approvals_to_create:
        db.add(ap)
    db.flush()

    # Set current step pointer
    current = next(
        (s for s in steps_to_create if s.status in {"waiting", "blocked", "in_progress", "ready"}),
        steps_to_create[-1] if steps_to_create else None,
    )
    wf.current_step_id = current.id if current else None
    req.processed_at = datetime.utcnow()

    record_audit_event(
        db,
        request_id=req.id,
        actor_id=actor.id if actor else "SYSTEM",
        actor_name=actor.name if actor else "WORKLINE Workflow Engine",
        actor_type="human" if actor else "system",
        department_name=req.department_name,
        action="request_processed",
        policy_ref="P-01..P-10",
        reason=wf.summary or f"Processed request into {wf.workflow_type} workflow.",
        previous_status=prev_status,
        new_status=req.status,
        execution_result="success",
        metadata={
            "workflow_id": wf.id,
            "approval_count": len(approvals_to_create),
            "split_request_ids": bundle.split_request_ids,
            "effective_amount_inr": bundle.effective_amount_inr,
        },
        timestamp=datetime.utcnow(),
    )
    db.commit()
    db.refresh(wf)
    return wf


def decide_approval(
    db: Session,
    *,
    approval_id: str,
    actor: User,
    decision: str,
    reason: str,
) -> Dict:
    """
    Human approval action with strict backend P-01, P-07, P-08, P-09, P-10 enforcement.
    """
    ap = db.query(Approval).filter(Approval.id == approval_id).first()
    if not ap:
        raise HTTPException(status_code=404, detail="Approval record not found.")

    if ap.status != "pending":
        raise HTTPException(status_code=409, detail=f"Approval is already '{ap.status}' and cannot be modified.")

    req = db.query(BusinessRequest).filter(BusinessRequest.id == ap.request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Parent request not found.")

    wf = db.query(WorkflowInstance).filter(WorkflowInstance.request_id == req.id).first()
    step = db.query(WorkflowStep).filter(WorkflowStep.id == ap.workflow_step_id).first()
    users_by_id = _user_map(db)

    # P-08: Nobody approves their own request
    if actor.id == req.sender_id:
        raise HTTPException(
            status_code=403,
            detail=f"Separation of duties violation (P-08): {actor.name} is the requester and cannot approve their own request.",
        )

    # Authorization: strictly require the resolved assigned approver (P-01, P-07, P-08, P-09).
    # No blanket Director override — e.g. Finance Head must approve P-04 budget exceptions,
    # IT Head must approve IT security reviews, and Procurement Head must approve single-source waivers.
    if actor.id != ap.assigned_approver_id:
        assigned_name = users_by_id[ap.assigned_approver_id].name if ap.assigned_approver_id in users_by_id else ap.assigned_approver_id
        raise HTTPException(
            status_code=403,
            detail=f"Unauthorised approver: this step ({ap.approval_type.replace('_', ' ')}) is assigned to {assigned_name} ({ap.assigned_approver_id}), not {actor.name} ({actor.id}).",
        )

    # P-01: Sequential order enforcement
    earlier_pending = (
        db.query(Approval)
        .filter(
            Approval.request_id == req.id,
            Approval.sequence_order < ap.sequence_order,
            Approval.status != "approved",
        )
        .order_by(Approval.sequence_order.asc())
        .first()
    )
    if earlier_pending and decision == "approve":
        raise HTTPException(
            status_code=409,
            detail=f"Out-of-sequence approval blocked (P-01): step #{earlier_pending.sequence_order} ({earlier_pending.approval_type}) must be approved first.",
        )

    # Upstream gate check: NEVER allow approving a purchase step while an upstream gate is blocked!
    if decision == "approve":
        gate_steps = (
            db.query(WorkflowStep)
            .filter(
                WorkflowStep.request_id == req.id,
                WorkflowStep.step_key.in_(["request_validation", "vendor_verification", "quote_verification", "budget_check"]),
            )
            .all()
        )
        for gs in gate_steps:
            if gs.status in {"blocked", "waiting"}:
                if gs.step_key == "budget_check" and ap.approval_type == "budget_exception":
                    continue
                if gs.step_key == "quote_verification" and ap.approval_type == "procurement_head":
                    continue
                raise HTTPException(
                    status_code=409,
                    detail=f"Blocked by upstream gate '{gs.step_name}' ({gs.policy_ref}): {gs.reason_for_waiting or 'Prerequisite check must be cleared first.'}",
                )

        if req.status in {"on_hold", "clarification_required"}:
            raise HTTPException(
                status_code=409,
                detail=f"Request is currently '{req.status}'. Resolve missing quotes, documents, or clarifications before approving.",
            )

    if decision == "reject" and not reason.strip():
        raise HTTPException(status_code=400, detail="A written reason is required when rejecting an approval (P-10).")

    now = datetime.utcnow()
    prev_status = req.status

    if decision == "approve":
        ap.status = "approved"
        ap.decided_by_id = actor.id
        ap.decided_at = now
        ap.decision_reason = reason.strip() or "Approved by authorised human reviewer."
        if step:
            step.status = "completed"
            step.work_started_at = step.work_started_at or now
            step.completed_at = now
            step.reason_for_waiting = None

        # Clear corresponding upstream gate step when an exception approval is granted!
        if ap.approval_type == "budget_exception":
            b_step = db.query(WorkflowStep).filter(WorkflowStep.request_id == req.id, WorkflowStep.step_key == "budget_check").first()
            if b_step:
                b_step.status = "completed"
                b_step.work_started_at = b_step.work_started_at or now
                b_step.completed_at = now
                b_step.reason_for_waiting = None
                b_step.notes = f"Cleared via written Finance Head budget exception by {actor.name}: {ap.decision_reason}"
            from .models import PolicyEvaluation
            p04_ev = db.query(PolicyEvaluation).filter(PolicyEvaluation.request_id == req.id, PolicyEvaluation.policy_id == "P04").first()
            if p04_ev:
                p04_ev.result = "Passed"
                p04_ev.evidence = f"{p04_ev.evidence} | Written exception approved by {actor.name} ({actor.id}): {ap.decision_reason}"
                p04_ev.required_action = "Budget exception granted; proceed with remaining approvals."
        elif ap.approval_type == "procurement_head":
            q_step = db.query(WorkflowStep).filter(WorkflowStep.request_id == req.id, WorkflowStep.step_key == "quote_verification").first()
            if q_step:
                q_step.status = "completed"
                q_step.completed_at = now
                q_step.reason_for_waiting = None
                q_step.notes = f"Cleared via single-source approval by {actor.name}: {ap.decision_reason}"

        # Unlock next approval step if any
        next_ap = (
            db.query(Approval)
            .filter(Approval.request_id == req.id, Approval.sequence_order > ap.sequence_order, Approval.status == "pending")
            .order_by(Approval.sequence_order.asc())
            .first()
        )
        if next_ap:
            next_step = db.query(WorkflowStep).filter(WorkflowStep.id == next_ap.workflow_step_id).first()
            if next_step:
                next_step.status = "waiting"
                next_step.became_ready_at = now
                next_step.deadline_at = add_working_days(now, wf.sla_days_per_step if wf else 2)
                next_step.reason_for_waiting = "Awaiting named human approval."
                next_ap.deadline_at = next_step.deadline_at
                if wf:
                    wf.current_step_id = next_step.id
                    wf.summary = f"Awaiting {next_ap.approval_type.replace('_', ' ')} approval ({next_ap.policy_ref})."
            next_user = users_by_id.get(next_ap.assigned_approver_id)
            if next_user:
                send_notification(
                    db,
                    request_id=req.id,
                    recipient_id=next_user.id,
                    recipient_name=next_user.name,
                    channel="notify",
                    message=f"[{req.id}] Your approval is now required ({next_ap.policy_ref}): {req.subject}.",
                    notification_type="approval_requested",
                    idempotency_key=f"apr-unlock-{next_ap.id}",
                    workflow_step_id=next_ap.workflow_step_id,
                )
        else:
            # All approvals done!
            if wf and wf.workflow_type == "vendor_onboarding":
                vendor = db.query(Vendor).filter(Vendor.name.ilike(req.vendor_name.strip())).first() if req.vendor_name else None
                if not vendor and req.vendor_name:
                    all_v = db.query(Vendor).all()
                    next_num = len(all_v) + 1
                    vendor = Vendor(
                        id=f"V{next_num:02d}",
                        name=req.vendor_name,
                        category="office",
                        status="approved",
                        gst_certificate=True,
                        pan_document=True,
                        bank_proof=True,
                    )
                    db.add(vendor)
                elif vendor:
                    vendor.status = "approved"
                    vendor.gst_certificate = True
                    vendor.pan_document = True
                    vendor.bank_proof = True
                # Mark procurement & finance approvers on vendor
                all_aps = db.query(Approval).filter(Approval.request_id == req.id).all()
                for a in all_aps:
                    if vendor and a.approval_type == "vendor_onboarding_proc":
                        vendor.procurement_approved_by = a.decided_by_id
                    if vendor and a.approval_type == "vendor_onboarding_fin":
                        vendor.finance_approved_by = a.decided_by_id
                act_step = db.query(WorkflowStep).filter(WorkflowStep.request_id == req.id, WorkflowStep.step_key == "vendor_activated").first()
                if act_step:
                    act_step.status = "completed"
                    act_step.completed_at = now
                req.status = "completed"
                wf.status = "completed"
                wf.completed_at = now
            else:
                po_step = db.query(WorkflowStep).filter(WorkflowStep.request_id == req.id, WorkflowStep.step_key == "po_release").first()
                if po_step:
                    po_step.status = "ready"
                    po_step.became_ready_at = now
                    po_step.reason_for_waiting = "All approvals complete. Ready for distinct human PO release (P-08, P-09)."
                    po_step.deadline_at = add_working_days(now, 1)
                    if wf:
                        wf.current_step_id = po_step.id
                        wf.status = "ready_for_po"
                        wf.summary = "All policy checks and human approvals complete. Ready for distinct human PO release (P-08, P-09)."
                req.status = "in_progress"
                # Update draft PO approved_by list
                po = db.query(PurchaseOrder).filter(PurchaseOrder.request_id == req.id).first()
                if po:
                    all_approved = [
                        a.decided_by_id for a in db.query(Approval).filter(Approval.request_id == req.id, Approval.status == "approved").all()
                        if a.decided_by_id
                    ]
                    po.approved_by_ids_json = json.dumps(all_approved)

        send_notification(
            db,
            request_id=req.id,
            recipient_id=req.sender_id,
            recipient_name=req.sender_name,
            channel="email",
            subject=f"[{req.id}] Stage Update: Approved by {actor.name}",
            message=f"Approval step '{ap.approval_type}' was approved by {actor.name} ({ap.policy_ref}). Reason: {ap.decision_reason}",
            notification_type="status_change",
            idempotency_key=f"apr-done-{ap.id}-approved",
            workflow_step_id=ap.workflow_step_id,
        )

    elif decision == "reject":
        ap.status = "rejected"
        ap.decided_by_id = actor.id
        ap.decided_at = now
        ap.decision_reason = reason.strip()
        if step:
            step.status = "rejected"
            step.completed_at = now
            step.reason_for_waiting = reason.strip()
        # Mark corresponding upstream gate step as rejected when exception approval is denied
        if ap.approval_type == "budget_exception":
            b_step = db.query(WorkflowStep).filter(WorkflowStep.request_id == req.id, WorkflowStep.step_key == "budget_check").first()
            if b_step:
                b_step.status = "rejected"
                b_step.completed_at = now
                b_step.reason_for_waiting = f"Budget exception rejected by {actor.name}: {ap.decision_reason}"
        # Skip remaining pending steps
        for rem in db.query(Approval).filter(Approval.request_id == req.id, Approval.sequence_order > ap.sequence_order, Approval.status == "pending").all():
            rem.status = "skipped"
            rst = db.query(WorkflowStep).filter(WorkflowStep.id == rem.workflow_step_id).first()
            if rst:
                rst.status = "skipped"
        req.status = "rejected"
        if wf:
            wf.status = "rejected"
            wf.completed_at = now
        send_notification(
            db,
            request_id=req.id,
            recipient_id=req.sender_id,
            recipient_name=req.sender_name,
            channel="email",
            subject=f"[{req.id}] Request Rejected by {actor.name}",
            message=f"Your request '{req.subject}' was rejected during '{ap.approval_type}' ({ap.policy_ref}). Reason: {ap.decision_reason}",
            notification_type="rejection",
            idempotency_key=f"apr-done-{ap.id}-rejected",
            workflow_step_id=ap.workflow_step_id,
        )

    else:  # request_info
        ap.status = "info_requested"
        ap.decided_by_id = actor.id
        ap.decided_at = now
        ap.decision_reason = reason.strip() or "Additional information requested."
        if step:
            step.status = "waiting"
            step.reason_for_waiting = f"More info requested by {actor.name}: {ap.decision_reason}"
        req.status = "clarification_required"
        req.is_clarification_needed = True
        req.clarification_note = ap.decision_reason
        send_notification(
            db,
            request_id=req.id,
            recipient_id=req.sender_id,
            recipient_name=req.sender_name,
            channel="email",
            subject=f"[{req.id}] Additional Information Requested",
            message=f"{actor.name} requested additional information on '{req.subject}': {ap.decision_reason}",
            notification_type="info_requested",
            idempotency_key=f"apr-info-{ap.id}-{int(now.timestamp())}",
            workflow_step_id=ap.workflow_step_id,
        )

    record_audit_event(
        db,
        request_id=req.id,
        actor_id=actor.id,
        actor_name=actor.name,
        actor_type="human",
        department_name=actor.department_name,
        action=f"approval_{decision}",
        policy_ref=ap.policy_ref,
        reason=ap.decision_reason or decision,
        previous_status=prev_status,
        new_status=req.status,
        execution_result="success",
        metadata={"approval_id": ap.id, "approval_type": ap.approval_type},
    )
    db.commit()
    return {"approval_id": ap.id, "status": ap.status, "request_status": req.status}


def release_purchase_order(
    db: Session,
    *,
    request_id: str,
    actor: User,
    note: Optional[str] = None,
    allow_retry_failed: bool = True,
) -> Dict:
    """
    Controlled PO release executing mock tool POST /po with strict P-01, P-08, P-09 checks.
    """
    req = db.query(BusinessRequest).filter(BusinessRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found.")

    if req.status == "rejected":
        raise HTTPException(status_code=409, detail="Rejected requests cannot release a Purchase Order.")

    # Idempotency check: if PO already released, return cleanly
    existing_po = db.query(PurchaseOrder).filter(PurchaseOrder.request_id == req.id).first()
    if existing_po and existing_po.status == "released":
        return {"po_number": existing_po.po_number, "status": "released", "already_released": True}

    # Verify the workflow itself is complete and ready for PO
    if req.status != "in_progress":
        raise HTTPException(
            status_code=409,
            detail=f"PO release blocked: request status is '{req.status}' (must be 'in_progress' after all approvals).",
        )

    # Verify all upstream policy gates are cleared (NEVER release PO past a blocked gate!)
    blocked_gates = (
        db.query(WorkflowStep)
        .filter(
            WorkflowStep.request_id == req.id,
            WorkflowStep.step_key.in_(["request_validation", "vendor_verification", "quote_verification", "budget_check"]),
            WorkflowStep.status.in_(["blocked", "waiting", "pending", "rejected"]),
        )
        .all()
    )
    if blocked_gates:
        names = ", ".join(f"{g.step_name} ({g.status})" for g in blocked_gates)
        raise HTTPException(
            status_code=409,
            detail=f"PO release blocked: upstream policy gate(s) not cleared — {names}.",
        )

    # P-03: Vendor must be approved before PO release
    if req.vendor_id:
        v_check = db.query(Vendor).filter(Vendor.id == req.vendor_id).first()
        if not v_check or v_check.status != "approved":
            raise HTTPException(
                status_code=409,
                detail=f"PO release blocked (P-03): vendor '{req.vendor_name}' is not approved.",
            )
    else:
        raise HTTPException(
            status_code=409,
            detail=f"PO release blocked (P-03): vendor '{req.vendor_name or 'unspecified'}' is not an approved directory vendor.",
        )

    # P-01: Must be strictly ready_for_po (all sequential approvals done!)
    all_approvals = db.query(Approval).filter(Approval.request_id == req.id).all()
    if not all_approvals:
        raise HTTPException(status_code=409, detail="No approvals exist for this request. Complete policy evaluation and approvals first (P-01).")

    unapproved = [a for a in all_approvals if a.status != "approved"]
    if unapproved:
        raise HTTPException(
            status_code=409,
            detail=f"PO release blocked (P-01): {len(unapproved)} approval step(s) are not yet approved.",
        )

    # P-04: Double-check remaining budget against amount — require approved budget_exception if exceeded!
    budget_check = db.query(Budget).filter(Budget.department_name == req.department_name, Budget.fiscal_quarter == "2026Q4").first()
    if budget_check and req.total_amount_inr and req.total_amount_inr > budget_check.remaining_inr:
        has_budget_exc = any(a.approval_type == "budget_exception" and a.status == "approved" for a in all_approvals)
        if not has_budget_exc:
            raise HTTPException(
                status_code=409,
                detail=f"PO release blocked (P-04): amount ₹{int(req.total_amount_inr):,} exceeds {req.department_name} remaining budget ₹{int(budget_check.remaining_inr):,} with no approved Finance Head exception.",
            )

    # P-08: Releaser must NOT be a purchase approver!
    approver_ids = {a.decided_by_id for a in all_approvals if a.decided_by_id}
    if actor.id in approver_ids:
        raise HTTPException(
            status_code=403,
            detail=f"Separation of duties violation (P-08): {actor.name} ({actor.id}) approved this purchase and may not release the PO.",
        )

    po = db.query(PurchaseOrder).filter(PurchaseOrder.request_id == req.id).first()
    if not po:
        if not req.vendor_name or not req.total_amount_inr:
            raise HTTPException(status_code=400, detail="Vendor and total amount are required to generate a PO.")
        po = PurchaseOrder(
            po_number=f"PO-2026-{req.id}",
            request_id=req.id,
            vendor_id=req.vendor_id,
            vendor_name=req.vendor_name,
            department_name=req.department_name,
            amount_inr=req.total_amount_inr,
            approved_by_ids_json=json.dumps(sorted(approver_ids)),
            status="draft",
        )
        db.add(po)
        db.flush()

    if po.status == "released":
        return {"po_number": po.po_number, "status": "released", "already_released": True}

    users_by_id = _user_map(db)
    approver_names = [users_by_id[uid].name for uid in sorted(approver_ids) if uid in users_by_id]
    approved_by_label = ", ".join(approver_names) if approver_names else actor.name

    exec_log = execute_mock_tool(
        db,
        tool="po",
        payload={
            "po_number": po.po_number,
            "vendor": po.vendor_name,
            "amount": po.amount_inr,
            "approved_by": approved_by_label,
            "released_by": actor.name,
            "request_id": req.id,
        },
        idempotency_key=f"po-release-{req.id}",
        request_id=req.id,
        allow_retry_failed=allow_retry_failed,
    )

    po.execution_log_id = exec_log.id
    po_step = db.query(WorkflowStep).filter(WorkflowStep.request_id == req.id, WorkflowStep.step_key == "po_release").first()
    comp_step = db.query(WorkflowStep).filter(WorkflowStep.request_id == req.id, WorkflowStep.step_key == "completion").first()
    wf = db.query(WorkflowInstance).filter(WorkflowInstance.request_id == req.id).first()

    if exec_log.status != "success":
        po.status = "failed"
        record_audit_event(
            db,
            request_id=req.id,
            actor_id=actor.id,
            actor_name=actor.name,
            actor_type="human",
            department_name=actor.department_name,
            action="po_release_failed",
            policy_ref="P-09, P-10",
            reason=exec_log.error_message or "Mock PO execution failed.",
            previous_status=req.status,
            new_status=req.status,
            execution_result="failed",
        )
        db.commit()
        raise HTTPException(status_code=502, detail=f"PO execution failed: {exec_log.error_message}")

    now = datetime.utcnow()
    prev_status = req.status
    po.status = "released"
    po.released_by_id = actor.id
    po.released_by_name = actor.name
    po.released_at = now
    po.approved_by_ids_json = json.dumps(sorted(approver_ids))

    # Deduct remaining budget in 2026Q4
    budget = db.query(Budget).filter(Budget.department_name == req.department_name, Budget.fiscal_quarter == "2026Q4").first()
    if budget:
        budget.spent_inr = round(budget.spent_inr + po.amount_inr, 2)
        budget.remaining_inr = round(budget.allocated_inr - budget.spent_inr, 2)

    if po_step:
        po_step.status = "completed"
        po_step.assigned_employee_id = actor.id
        po_step.assigned_employee_name = actor.name
        po_step.completed_at = now
        po_step.reason_for_waiting = None
    if comp_step:
        comp_step.status = "completed"
        comp_step.completed_at = now
    req.status = "completed"
    if wf:
        wf.status = "completed"
        wf.completed_at = now
        wf.current_step_id = comp_step.id if comp_step else None

    send_notification(
        db,
        request_id=req.id,
        recipient_id=req.sender_id,
        recipient_name=req.sender_name,
        channel="email",
        subject=f"[{req.id}] Purchase Order Released: {po.po_number}",
        message=f"PO {po.po_number} for ₹{int(po.amount_inr):,} to {po.vendor_name} was released by {actor.name}. Approved by: {approved_by_label}.",
        notification_type="po_released",
        idempotency_key=f"po-notif-{req.id}",
        workflow_step_id=comp_step.id if comp_step else None,
    )

    record_audit_event(
        db,
        request_id=req.id,
        actor_id=actor.id,
        actor_name=actor.name,
        actor_type="human",
        department_name=actor.department_name,
        action="po_released",
        policy_ref="P-01, P-08, P-09, P-10",
        reason=note or f"Released {po.po_number} after all approvals ({approved_by_label}).",
        previous_status=prev_status,
        new_status="completed",
        execution_result="success",
        metadata={"po_number": po.po_number, "vendor": po.vendor_name, "amount_inr": po.amount_inr, "approved_by": approved_by_label},
    )
    db.commit()
    return {
        "po_number": po.po_number,
        "status": "released",
        "released_by": actor.name,
        "approved_by": approved_by_label,
        "execution_log_id": exec_log.id,
    }


def run_sla_check(db: Session, reference_date: datetime) -> Dict:
    """
    Evaluate P-06 working-day SLAs on all pending approvals:
      - Standard: reminder on working day 2, escalate to manager on working day 3.
      - Urgent (with valid reason): 1 working day per step, escalate after day 1.
    """
    users_by_id = _user_map(db)
    pending = db.query(Approval).filter(Approval.status == "pending").all()
    reminders = 0
    escalations = 0

    for ap in pending:
        step = db.query(WorkflowStep).filter(WorkflowStep.id == ap.workflow_step_id).first()
        if not step or step.status != "waiting" or not step.became_ready_at:
            continue
        wf = db.query(WorkflowInstance).filter(WorkflowInstance.id == step.workflow_id).first()
        sla_days = wf.sla_days_per_step if wf else 2
        elapsed = working_days_between(step.became_ready_at.date(), reference_date.date())
        assigned = users_by_id.get(ap.assigned_approver_id)

        if elapsed >= sla_days + 1 and not ap.is_escalated:
            mgr = users_by_id.get(assigned.reports_to) if (assigned and assigned.reports_to) else None
            ap.is_escalated = True
            step.status = "escalated"
            step.escalated_at = reference_date
            if mgr:
                ap.escalated_from_id = ap.assigned_approver_id
                ap.assigned_approver_id = mgr.id
                step.assigned_employee_id = mgr.id
                step.assigned_employee_name = mgr.name
            target = mgr or assigned
            if target:
                send_notification(
                    db,
                    request_id=ap.request_id,
                    recipient_id=target.id,
                    recipient_name=target.name,
                    channel="notify",
                    message=f"[{ap.request_id}] SLA ESCALATION (P-06): Step '{step.step_name}' exceeded {sla_days} working day(s) ({elapsed} elapsed).",
                    notification_type="escalation",
                    idempotency_key=f"sla-esc-{ap.id}",
                    workflow_step_id=step.id,
                )
            record_audit_event(
                db,
                request_id=ap.request_id,
                actor_id="SYSTEM",
                actor_name="WORKLINE SLA Monitor",
                actor_type="system",
                department_name=step.department_name,
                action="sla_escalated",
                policy_ref="P-06",
                reason=f"Exceeded {sla_days} working-day SLA ({elapsed} working days elapsed).",
                previous_status="waiting",
                new_status="escalated",
                execution_result="success",
            )
            escalations += 1
        elif elapsed >= sla_days and not ap.is_reminded:
            ap.is_reminded = True
            step.reminder_sent_at = reference_date
            if assigned:
                send_notification(
                    db,
                    request_id=ap.request_id,
                    recipient_id=assigned.id,
                    recipient_name=assigned.name,
                    channel="notify",
                    message=f"[{ap.request_id}] SLA Reminder (P-06): Approval step '{step.step_name}' is due today ({sla_days} working day SLA).",
                    notification_type="reminder",
                    idempotency_key=f"sla-rem-{ap.id}",
                    workflow_step_id=step.id,
                )
            reminders += 1

    db.commit()
    return {"checked": len(pending), "reminders_sent": reminders, "escalations_triggered": escalations}
