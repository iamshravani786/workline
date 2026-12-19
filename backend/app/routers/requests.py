import json
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session
from ..auth import get_current_user, resolve_actor
from ..calendar_utils import parse_iso_datetime
from ..database import get_db
from ..models import (
    Approval,
    AuditEvent,
    Budget,
    BusinessRequest,
    ExecutionLog,
    Notification,
    PolicyEvaluation,
    PurchaseOrder,
    RequestItem,
    User,
    Vendor,
    WorkflowInstance,
    WorkflowStep,
)
from ..nlp import extract_request_details
from ..schemas import CreateRequestInput, ExtractRequestInput, ReleasePOInput, UpdateRequestInput
from ..workflow_engine import process_request, release_purchase_order

router = APIRouter(prefix="/api/requests", tags=["requests"])


def _serialize_request(r: BusinessRequest) -> dict:
    return {
        "id": r.id,
        "received_at": r.received_at.isoformat() if r.received_at else None,
        "sender_name": r.sender_name,
        "sender_id": r.sender_id,
        "department_name": r.department_name,
        "subject": r.subject,
        "body": r.body,
        "category": r.category,
        "status": r.status,
        "vendor_id": r.vendor_id,
        "vendor_name": r.vendor_name,
        "item_description": r.item_description,
        "quantity": r.quantity,
        "unit_price_inr": r.unit_price_inr,
        "total_amount_inr": r.total_amount_inr,
        "quote_count": r.quote_count,
        "quotes_attached": r.quotes_attached,
        "single_source_reason": r.single_source_reason,
        "urgency": r.urgency,
        "urgency_reason": r.urgency_reason,
        "required_date": r.required_date,
        "stores_employee_or_customer_data": r.stores_employee_or_customer_data,
        "has_gst_doc": r.has_gst_doc,
        "has_pan_doc": r.has_pan_doc,
        "has_bank_proof": r.has_bank_proof,
        "justification": r.justification,
        "policy_answer": r.policy_answer,
        "duplicate_of_id": r.duplicate_of_id,
        "related_request_ids": json.loads(r.related_request_ids_json or "[]"),
        "split_group_amount_inr": r.split_group_amount_inr,
        "is_clarification_needed": r.is_clarification_needed,
        "clarification_note": r.clarification_note,
        "missing_fields": json.loads(r.missing_fields_json or "[]"),
        "extracted": json.loads(r.extracted_json) if r.extracted_json else None,
        "processed_at": r.processed_at.isoformat() if r.processed_at else None,
    }


@router.get("")
def list_requests(
    search: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    department: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    sort: str = Query(default="received_desc"),
    db: Session = Depends(get_db),
):
    q = db.query(BusinessRequest)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(
            BusinessRequest.id.ilike(like),
            BusinessRequest.subject.ilike(like),
            BusinessRequest.body.ilike(like),
            BusinessRequest.sender_name.ilike(like),
            BusinessRequest.vendor_name.ilike(like),
        ))
    if status:
        q = q.filter(BusinessRequest.status == status)
    if department:
        q = q.filter(BusinessRequest.department_name == department)
    if category:
        q = q.filter(BusinessRequest.category == category)

    if sort == "received_asc":
        q = q.order_by(BusinessRequest.received_at.asc())
    elif sort == "amount_desc":
        q = q.order_by(BusinessRequest.total_amount_inr.desc().nullslast())
    elif sort == "amount_asc":
        q = q.order_by(BusinessRequest.total_amount_inr.asc().nullslast())
    elif sort == "id_asc":
        q = q.order_by(BusinessRequest.id.asc())
    else:
        q = q.order_by(BusinessRequest.received_at.desc())

    items = q.all()
    return {"total": len(items), "items": [_serialize_request(r) for r in items]}


@router.post("/extract")
def preview_extraction(payload: ExtractRequestInput, db: Session = Depends(get_db)):
    extracted = extract_request_details(
        db,
        subject=payload.subject,
        body=payload.body,
        sender_id=payload.sender_id,
        sender_name=payload.sender_name,
        department_name=payload.department_name,
    )
    return extracted


@router.post("")
def create_request(
    payload: CreateRequestInput,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    sender = db.query(User).filter(User.id == payload.sender_id).first()
    if not sender:
        raise HTTPException(status_code=400, detail=f"Unknown sender employee ID: {payload.sender_id}")

    # Generate sequential request ID (e.g., R032+)
    existing_ids = [r.id for r in db.query(BusinessRequest.id).all()]
    max_num = 0
    for rid in existing_ids:
        if rid.startswith("R") and rid[1:].isdigit():
            max_num = max(max_num, int(rid[1:]))
    new_id = f"R{max_num + 1:03d}"

    vendor = None
    if payload.vendor_name:
        vendor = db.query(Vendor).filter(Vendor.name.ilike(payload.vendor_name.strip())).first()

    # Re-run extraction strictly for metadata/policy_answer preservation
    ext = extract_request_details(
        db,
        subject=payload.subject,
        body=payload.body,
        sender_id=sender.id,
        department_name=payload.department_name or sender.department_name,
    )

    total_amt = payload.total_amount_inr
    if total_amt is None and payload.quantity and payload.unit_price_inr:
        total_amt = round(payload.quantity * payload.unit_price_inr, 2)

    req = BusinessRequest(
        id=new_id,
        received_at=parse_iso_datetime(payload.received_at) or datetime.utcnow(),
        sender_name=sender.name,
        sender_id=sender.id,
        department_name=payload.department_name or sender.department_name,
        subject=payload.subject.strip(),
        body=payload.body.strip(),
        category=payload.category or ext["category"],
        status="new",
        extracted_json=json.dumps(ext, default=str),
        vendor_id=vendor.id if vendor else None,
        vendor_name=payload.vendor_name.strip() if payload.vendor_name else None,
        item_description=payload.item_description or ext["item_description"],
        quantity=payload.quantity,
        unit_price_inr=payload.unit_price_inr,
        total_amount_inr=total_amt,
        quote_count=payload.quote_count,
        quotes_attached=payload.quotes_attached,
        single_source_reason=payload.single_source_reason,
        urgency=payload.urgency,
        urgency_reason=payload.urgency_reason,
        required_date=payload.required_date,
        stores_employee_or_customer_data=payload.stores_employee_or_customer_data,
        has_gst_doc=payload.has_gst_doc,
        has_pan_doc=payload.has_pan_doc,
        has_bank_proof=payload.has_bank_proof,
        justification=payload.justification,
        policy_answer=ext["policy_answer"],
        missing_fields_json=json.dumps(ext["missing_fields"]),
    )
    db.add(req)
    db.flush()

    if req.item_description:
        db.add(RequestItem(
            request_id=req.id,
            description=req.item_description,
            quantity=req.quantity or 1,
            unit_price_inr=req.unit_price_inr,
            total_price_inr=req.total_amount_inr,
            vendor_name=req.vendor_name,
        ))
    db.commit()

    if payload.auto_process:
        process_request(db, req, actor=current_user or sender, force_reextract=False, notify_tools=True)
        db.refresh(req)

    return _serialize_request(req)


@router.get("/{request_id}")
def get_request(request_id: str, db: Session = Depends(get_db)):
    req = db.query(BusinessRequest).filter(BusinessRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found.")
    data = _serialize_request(req)
    data["policy_checks"] = [
        {
            "policy_id": c.policy_id,
            "policy_code": c.policy_code,
            "policy_name": c.policy_name,
            "result": c.result,
            "evidence": c.evidence,
            "reason": c.reason,
            "required_action": c.required_action,
            "responsible_person": c.responsible_person,
            "timestamp": c.timestamp.isoformat() if c.timestamp else None,
        }
        for c in db.query(PolicyEvaluation).filter(PolicyEvaluation.request_id == request_id).order_by(PolicyEvaluation.policy_id.asc()).all()
    ]
    po = db.query(PurchaseOrder).filter(PurchaseOrder.request_id == request_id).first()
    data["purchase_order"] = (
        {
            "po_number": po.po_number,
            "vendor_name": po.vendor_name,
            "amount_inr": po.amount_inr,
            "status": po.status,
            "approved_by_ids": json.loads(po.approved_by_ids_json or "[]"),
            "released_by_id": po.released_by_id,
            "released_by_name": po.released_by_name,
            "released_at": po.released_at.isoformat() if po.released_at else None,
        }
        if po else None
    )
    return data


@router.patch("/{request_id}")
def update_request(
    request_id: str,
    payload: UpdateRequestInput,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    req = db.query(BusinessRequest).filter(BusinessRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found.")
    for field in [
        "vendor_name", "item_description", "quantity", "unit_price_inr", "total_amount_inr",
        "quote_count", "quotes_attached", "single_source_reason", "urgency", "urgency_reason",
        "required_date", "stores_employee_or_customer_data", "has_gst_doc", "has_pan_doc",
        "has_bank_proof", "justification",
    ]:
        val = getattr(payload, field)
        if val is not None:
            setattr(req, field, val)
    if payload.vendor_name is not None:
        v = db.query(Vendor).filter(Vendor.name.ilike(payload.vendor_name.strip())).first()
        req.vendor_id = v.id if v else None
    db.commit()
    if payload.reprocess:
        process_request(db, req, actor=current_user, force_reextract=False, notify_tools=True)
    db.refresh(req)
    return _serialize_request(req)


@router.post("/{request_id}/process")
def trigger_process(
    request_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    req = db.query(BusinessRequest).filter(BusinessRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found.")
    wf = process_request(db, req, actor=current_user, force_reextract=False, notify_tools=True)
    db.refresh(req)
    return {"request": _serialize_request(req), "workflow_id": wf.id, "workflow_status": wf.status}


@router.post("/{request_id}/release-po")
def trigger_release_po(
    request_id: str,
    payload: ReleasePOInput,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    actor = resolve_actor(db, current_user, payload.actor_id, required=True)
    return release_purchase_order(db, request_id=request_id, actor=actor, note=payload.note)


@router.get("/{request_id}/decision-history")
def get_decision_history(request_id: str, db: Session = Depends(get_db)):
    req = db.query(BusinessRequest).filter(BusinessRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found.")

    users = {u.id: u for u in db.query(User).all()}
    vendor = db.query(Vendor).filter(Vendor.id == req.vendor_id).first() if req.vendor_id else (
        db.query(Vendor).filter(Vendor.name.ilike(req.vendor_name.strip())).first() if req.vendor_name else None
    )
    budget = db.query(Budget).filter(Budget.department_name == req.department_name, Budget.fiscal_quarter == "2026Q4").first()
    checks = db.query(PolicyEvaluation).filter(PolicyEvaluation.request_id == request_id).order_by(PolicyEvaluation.policy_id.asc()).all()
    wf = db.query(WorkflowInstance).filter(WorkflowInstance.request_id == request_id).first()
    steps = db.query(WorkflowStep).filter(WorkflowStep.request_id == request_id).order_by(WorkflowStep.step_order.asc()).all()
    approvals = db.query(Approval).filter(Approval.request_id == request_id).order_by(Approval.sequence_order.asc()).all()
    notifs = db.query(Notification).filter(Notification.request_id == request_id).order_by(Notification.created_at.asc()).all()
    execs = db.query(ExecutionLog).filter(ExecutionLog.request_id == request_id).order_by(ExecutionLog.executed_at.asc()).all()
    audits = db.query(AuditEvent).filter(AuditEvent.request_id == request_id).order_by(AuditEvent.timestamp.asc(), AuditEvent.id.asc()).all()
    po = db.query(PurchaseOrder).filter(PurchaseOrder.request_id == request_id).first()

    # Related requests details (e.g. R009 <-> R010, R031 -> R001)
    related_ids = json.loads(req.related_request_ids_json or "[]")
    if req.duplicate_of_id and req.duplicate_of_id not in related_ids:
        related_ids.append(req.duplicate_of_id)
    related_reqs = [
        {"id": r.id, "subject": r.subject, "sender_name": r.sender_name, "department_name": r.department_name, "vendor_name": r.vendor_name, "total_amount_inr": r.total_amount_inr, "received_at": r.received_at.isoformat() if r.received_at else None, "status": r.status}
        for r in db.query(BusinessRequest).filter(BusinessRequest.id.in_(related_ids)).all()
    ] if related_ids else []

    next_action = "Completed."
    if req.status == "rejected":
        next_action = "No further purchase action. Review P-03 rejection evidence and Procurement alert."
    elif req.status == "answered":
        next_action = "Policy enquiry answered directly from Meridian policy documents."
    elif req.status == "clarification_required":
        next_action = req.clarification_note or "Provide missing request information before routing."
    elif req.status == "on_hold":
        next_action = wf.summary if wf and wf.summary else "Resolve missing quotes or pending vendor requirements."
    elif wf and wf.status == "ready_for_po":
        next_action = "Release Purchase Order via an authorised Procurement user distinct from purchase approvers (P-08, P-09)."
    elif req.status == "waiting_approval":
        next_ap = next((a for a in approvals if a.status == "pending"), None)
        if next_ap:
            u = users.get(next_ap.assigned_approver_id)
            next_action = f"Awaiting {next_ap.approval_type.replace('_', ' ')} approval from {u.name if u else next_ap.assigned_approver_id} ({next_ap.policy_ref})."

    return {
        "request": _serialize_request(req),
        "vendor_check": (
            {"id": vendor.id, "name": vendor.name, "category": vendor.category, "status": vendor.status, "note": vendor.note, "gst_certificate": vendor.gst_certificate, "pan_document": vendor.pan_document, "bank_proof": vendor.bank_proof}
            if vendor else None
        ),
        "budget_check": (
            {
                "department_name": budget.department_name,
                "fiscal_quarter": budget.fiscal_quarter,
                "allocated_inr": budget.allocated_inr,
                "spent_inr": budget.spent_inr,
                "remaining_inr": budget.remaining_inr,
                "request_amount_inr": req.total_amount_inr,
                "exceeds_budget": bool(req.total_amount_inr and req.total_amount_inr > budget.remaining_inr),
            }
            if budget else None
        ),
        "quote_check": {
            "effective_amount_inr": req.split_group_amount_inr or req.total_amount_inr,
            "quote_count": req.quote_count,
            "quotes_attached": req.quotes_attached,
            "single_source_reason": req.single_source_reason,
            "required_quotes": (
                None if (req.split_group_amount_inr or req.total_amount_inr) is None
                else ("CLARIFY" if (req.split_group_amount_inr or req.total_amount_inr) == 50000
                      else (3 if (req.split_group_amount_inr or req.total_amount_inr) > 200000
                            else (2 if (req.split_group_amount_inr or req.total_amount_inr) > 50000 else 0)))
            ),
        },
        "related_requests": related_reqs,
        "policy_evaluations": [
            {
                "policy_id": c.policy_id,
                "policy_code": c.policy_code,
                "policy_name": c.policy_name,
                "result": c.result,
                "evidence": c.evidence,
                "reason": c.reason,
                "required_action": c.required_action,
                "responsible_person": c.responsible_person,
                "timestamp": c.timestamp.isoformat() if c.timestamp else None,
            }
            for c in checks
        ],
        "workflow": (
            {"id": wf.id, "workflow_type": wf.workflow_type, "status": wf.status, "sla_days_per_step": wf.sla_days_per_step, "is_urgent": wf.is_urgent, "summary": wf.summary}
            if wf else None
        ),
        "approval_hierarchy": [
            {
                "id": a.id,
                "sequence_order": a.sequence_order,
                "approval_type": a.approval_type,
                "original_approver_name": users[a.original_approver_id].name if a.original_approver_id in users else None,
                "assigned_approver_id": a.assigned_approver_id,
                "assigned_approver_name": users[a.assigned_approver_id].name if a.assigned_approver_id in users else None,
                "delegated_from_name": users[a.delegated_from_id].name if a.delegated_from_id in users else None,
                "escalated_from_name": users[a.escalated_from_id].name if a.escalated_from_id in users else None,
                "status": a.status,
                "policy_ref": a.policy_ref,
                "reason_required": a.reason_required,
                "decision_reason": a.decision_reason,
                "decided_by_name": users[a.decided_by_id].name if a.decided_by_id in users else None,
                "decided_at": a.decided_at.isoformat() if a.decided_at else None,
                "deadline_at": a.deadline_at.isoformat() if a.deadline_at else None,
            }
            for a in approvals
        ],
        "workflow_steps": [
            {
                "id": s.id,
                "step_order": s.step_order,
                "step_key": s.step_key,
                "step_name": s.step_name,
                "department_name": s.department_name,
                "assigned_employee_name": s.assigned_employee_name,
                "status": s.status,
                "policy_ref": s.policy_ref,
                "required_action": s.required_action,
                "reason_for_waiting": s.reason_for_waiting,
                "completed_at": s.completed_at.isoformat() if s.completed_at else None,
            }
            for s in steps
        ],
        "purchase_order": (
            {
                "po_number": po.po_number,
                "vendor_name": po.vendor_name,
                "amount_inr": po.amount_inr,
                "status": po.status,
                "approved_by_ids": json.loads(po.approved_by_ids_json or "[]"),
                "released_by_name": po.released_by_name,
                "released_at": po.released_at.isoformat() if po.released_at else None,
            }
            if po else None
        ),
        "notifications": [
            {
                "id": n.id,
                "channel": n.channel,
                "recipient_name": n.recipient_name,
                "subject": n.subject,
                "message": n.message,
                "notification_type": n.notification_type,
                "status": n.status,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notifs
        ],
        "execution_logs": [
            {
                "id": e.id,
                "tool": e.tool,
                "endpoint": e.endpoint,
                "status": e.status,
                "payload": json.loads(e.payload_json),
                "response": json.loads(e.response_json) if e.response_json else None,
                "error_message": e.error_message,
                "attempt_count": e.attempt_count,
                "executed_at": e.executed_at.isoformat() if e.executed_at else None,
            }
            for e in execs
        ],
        "audit_events": [
            {
                "event_uid": a.event_uid,
                "timestamp": a.timestamp.isoformat() if a.timestamp else None,
                "actor_name": a.actor_name,
                "actor_type": a.actor_type,
                "action": a.action,
                "policy_ref": a.policy_ref,
                "reason": a.reason,
                "previous_status": a.previous_status,
                "new_status": a.new_status,
            }
            for a in audits
        ],
        "next_required_action": next_action,
    }
