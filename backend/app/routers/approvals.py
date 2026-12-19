from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from ..auth import get_current_user, resolve_actor
from ..database import get_db
from ..models import Approval, Budget, BusinessRequest, PolicyEvaluation, User, Vendor
from ..schemas import ApprovalDecisionInput
from ..workflow_engine import decide_approval

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


@router.get("")
def list_approvals(
    status: Optional[str] = Query(default=None),
    assigned_to: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(Approval)
    if status:
        q = q.filter(Approval.status == status)
    if assigned_to:
        q = q.filter(Approval.assigned_approver_id == assigned_to)
    items = q.order_by(Approval.created_at.desc(), Approval.request_id.asc(), Approval.sequence_order.asc()).all()
    users = {u.id: u for u in db.query(User).all()}
    reqs = {r.id: r for r in db.query(BusinessRequest).all()}
    result = []
    for a in items:
        r = reqs.get(a.request_id)
        result.append({
            "id": a.id,
            "request_id": a.request_id,
            "subject": r.subject if r else a.request_id,
            "sender_name": r.sender_name if r else "",
            "department_name": r.department_name if r else "",
            "vendor_name": r.vendor_name if r else None,
            "total_amount_inr": r.total_amount_inr if r else None,
            "request_status": r.status if r else None,
            "sequence_order": a.sequence_order,
            "approval_type": a.approval_type,
            "original_approver_id": a.original_approver_id,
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
            "is_human_required": a.is_human_required,
            "is_escalated": a.is_escalated,
        })
    return {"total": len(result), "items": result}


@router.get("/{approval_id}")
def get_approval_detail(approval_id: str, db: Session = Depends(get_db)):
    a = db.query(Approval).filter(Approval.id == approval_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Approval not found.")
    req = db.query(BusinessRequest).filter(BusinessRequest.id == a.request_id).first()
    users = {u.id: u for u in db.query(User).all()}
    vendor = db.query(Vendor).filter(Vendor.id == req.vendor_id).first() if (req and req.vendor_id) else None
    budget = db.query(Budget).filter(Budget.department_name == req.department_name, Budget.fiscal_quarter == "2026Q4").first() if req else None
    checks = db.query(PolicyEvaluation).filter(PolicyEvaluation.request_id == a.request_id).order_by(PolicyEvaluation.policy_id.asc()).all()
    earlier = db.query(Approval).filter(Approval.request_id == a.request_id).order_by(Approval.sequence_order.asc()).all()
    from ..models import WorkflowStep
    gate_steps = (
        db.query(WorkflowStep)
        .filter(
            WorkflowStep.request_id == a.request_id,
            WorkflowStep.step_key.in_(["request_validation", "vendor_verification", "quote_verification", "budget_check"]),
        )
        .order_by(WorkflowStep.step_order.asc())
        .all()
    )
    blocking_gates = []
    for gs in gate_steps:
        if gs.status in {"blocked", "waiting"}:
            if gs.step_key == "budget_check" and a.approval_type == "budget_exception":
                continue
            if gs.step_key == "quote_verification" and a.approval_type == "procurement_head":
                continue
            blocking_gates.append({
                "step_name": gs.step_name,
                "policy_ref": gs.policy_ref,
                "status": gs.status,
                "reason": gs.reason_for_waiting,
            })
    earlier_unapproved = [
        ch for ch in earlier if ch.sequence_order < a.sequence_order and ch.status != "approved"
    ]
    all_approved = bool(earlier) and all(ch.status == "approved" for ch in earlier)
    all_gates_clear = all(gs.status == "completed" for gs in gate_steps)

    return {
        "approval": {
            "id": a.id,
            "request_id": a.request_id,
            "sequence_order": a.sequence_order,
            "approval_type": a.approval_type,
            "assigned_approver_id": a.assigned_approver_id,
            "assigned_approver_name": users[a.assigned_approver_id].name if a.assigned_approver_id in users else None,
            "original_approver_name": users[a.original_approver_id].name if a.original_approver_id in users else None,
            "delegated_from_name": users[a.delegated_from_id].name if a.delegated_from_id in users else None,
            "escalated_from_name": users[a.escalated_from_id].name if a.escalated_from_id in users else None,
            "status": a.status,
            "policy_ref": a.policy_ref,
            "reason_required": a.reason_required,
            "decision_reason": a.decision_reason,
            "decided_by_name": users[a.decided_by_id].name if a.decided_by_id in users else None,
            "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            "deadline_at": a.deadline_at.isoformat() if a.deadline_at else None,
            "is_human_required": a.is_human_required,
        },
        "request": {
            "id": req.id,
            "subject": req.subject,
            "body": req.body,
            "sender_name": req.sender_name,
            "sender_id": req.sender_id,
            "department_name": req.department_name,
            "vendor_name": req.vendor_name,
            "total_amount_inr": req.total_amount_inr,
            "quote_count": req.quote_count,
            "quotes_attached": req.quotes_attached,
            "urgency": req.urgency,
            "urgency_reason": req.urgency_reason,
            "status": req.status,
            "split_group_amount_inr": req.split_group_amount_inr,
            "received_at": req.received_at.isoformat() if req.received_at else None,
        } if req else None,
        "vendor": (
            {"id": vendor.id, "name": vendor.name, "status": vendor.status, "category": vendor.category, "note": vendor.note}
            if vendor else None
        ),
        "budget": (
            {"department_name": budget.department_name, "allocated_inr": budget.allocated_inr, "spent_inr": budget.spent_inr, "remaining_inr": budget.remaining_inr}
            if budget else None
        ),
        "policy_checks": [
            {
                "policy_code": c.policy_code,
                "policy_name": c.policy_name,
                "result": c.result,
                "evidence": c.evidence,
                "reason": c.reason,
                "required_action": c.required_action,
            }
            for c in checks
        ],
        "chain": [
            {
                "id": ch.id,
                "sequence_order": ch.sequence_order,
                "approval_type": ch.approval_type,
                "assigned_approver_name": users[ch.assigned_approver_id].name if ch.assigned_approver_id in users else None,
                "status": ch.status,
            }
            for ch in earlier
        ],
        "blocking_gates": blocking_gates,
        "has_earlier_unapproved": len(earlier_unapproved) > 0,
        "can_release_po": bool(req and req.status == "in_progress" and all_approved and all_gates_clear),
    }


@router.post("/{approval_id}/decide")
def decide(
    approval_id: str,
    payload: ApprovalDecisionInput,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    actor = resolve_actor(db, current_user, payload.actor_id, required=True)
    return decide_approval(
        db,
        approval_id=approval_id,
        actor=actor,
        decision=payload.decision,
        reason=payload.reason,
    )
