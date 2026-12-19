import json
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..auth import get_current_user, resolve_actor
from ..database import get_db
from ..execution import record_audit_event
from ..models import AuditEvent, BusinessRequest, User, WorkflowInstance, WorkflowStep
from ..schemas import StepStatusUpdateInput

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


@router.get("")
def list_workflows(db: Session = Depends(get_db)):
    wfs = db.query(WorkflowInstance).order_by(WorkflowInstance.started_at.desc()).all()
    reqs = {r.id: r for r in db.query(BusinessRequest).all()}
    result = []
    for w in wfs:
        r = reqs.get(w.request_id)
        steps = db.query(WorkflowStep).filter(WorkflowStep.workflow_id == w.id).all()
        done_count = sum(1 for s in steps if s.status == "completed")
        result.append({
            "id": w.id,
            "request_id": w.request_id,
            "subject": r.subject if r else w.request_id,
            "sender_name": r.sender_name if r else "",
            "department_name": r.department_name if r else "",
            "total_amount_inr": r.total_amount_inr if r else None,
            "vendor_name": r.vendor_name if r else None,
            "workflow_type": w.workflow_type,
            "status": w.status,
            "request_status": r.status if r else None,
            "is_urgent": w.is_urgent,
            "sla_days_per_step": w.sla_days_per_step,
            "total_steps": len(steps),
            "completed_steps": done_count,
            "summary": w.summary,
            "started_at": w.started_at.isoformat() if w.started_at else None,
            "completed_at": w.completed_at.isoformat() if w.completed_at else None,
        })
    return {"total": len(result), "items": result}


@router.get("/{request_id}")
def get_workflow_detail(request_id: str, db: Session = Depends(get_db)):
    wf = db.query(WorkflowInstance).filter(WorkflowInstance.request_id == request_id).first()
    if not wf:
        raise HTTPException(status_code=404, detail=f"No workflow found for request {request_id}.")
    req = db.query(BusinessRequest).filter(BusinessRequest.id == request_id).first()
    steps = db.query(WorkflowStep).filter(WorkflowStep.workflow_id == wf.id).order_by(WorkflowStep.step_order.asc()).all()
    timeline = db.query(AuditEvent).filter(AuditEvent.request_id == request_id).order_by(AuditEvent.timestamp.asc(), AuditEvent.id.asc()).all()
    return {
        "workflow": {
            "id": wf.id,
            "request_id": wf.request_id,
            "workflow_type": wf.workflow_type,
            "status": wf.status,
            "current_step_id": wf.current_step_id,
            "sla_days_per_step": wf.sla_days_per_step,
            "is_urgent": wf.is_urgent,
            "summary": wf.summary,
            "started_at": wf.started_at.isoformat() if wf.started_at else None,
            "completed_at": wf.completed_at.isoformat() if wf.completed_at else None,
        },
        "request": {
            "id": req.id,
            "subject": req.subject,
            "sender_name": req.sender_name,
            "department_name": req.department_name,
            "vendor_name": req.vendor_name,
            "total_amount_inr": req.total_amount_inr,
            "status": req.status,
            "urgency": req.urgency,
        } if req else None,
        "steps": [
            {
                "id": s.id,
                "step_order": s.step_order,
                "step_key": s.step_key,
                "step_name": s.step_name,
                "department_name": s.department_name,
                "assigned_employee_id": s.assigned_employee_id,
                "assigned_employee_name": s.assigned_employee_name,
                "responsible_type": s.responsible_type,
                "status": s.status,
                "depends_on": json.loads(s.depends_on_json or "[]"),
                "policy_ref": s.policy_ref,
                "required_action": s.required_action,
                "reason_for_waiting": s.reason_for_waiting,
                "notes": s.notes,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "became_ready_at": s.became_ready_at.isoformat() if s.became_ready_at else None,
                "work_started_at": s.work_started_at.isoformat() if s.work_started_at else None,
                "deadline_at": s.deadline_at.isoformat() if s.deadline_at else None,
                "completed_at": s.completed_at.isoformat() if s.completed_at else None,
            }
            for s in steps
        ],
        "timeline": [
            {
                "event_uid": e.event_uid,
                "timestamp": e.timestamp.isoformat() if e.timestamp else None,
                "actor_name": e.actor_name,
                "actor_type": e.actor_type,
                "action": e.action,
                "policy_ref": e.policy_ref,
                "reason": e.reason,
                "previous_status": e.previous_status,
                "new_status": e.new_status,
            }
            for e in timeline
        ],
    }


@router.post("/steps/{step_id}/status")
def update_step_status(
    step_id: str,
    payload: StepStatusUpdateInput,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    actor = resolve_actor(db, current_user, payload.actor_id, required=True)
    step = db.query(WorkflowStep).filter(WorkflowStep.id == step_id).first()
    if not step:
        raise HTTPException(status_code=404, detail="Workflow step not found.")
    # Prevent bypassing human approval / PO release via generic step update
    guarded_keys = {
        "line_manager", "dept_head", "finance_head", "director", "it_security",
        "procurement_head", "budget_exception", "vendor_onboarding_proc",
        "vendor_onboarding_fin", "po_release",
    }
    if step.step_key in guarded_keys and payload.status == "completed":
        raise HTTPException(
            status_code=403,
            detail="Approval and PO release steps must be completed through the dedicated Approvals / Release PO endpoints (P-09).",
        )
    # Prevent manually marking policy verification gates complete while still blocked/waiting!
    gate_keys = {"request_validation", "vendor_verification", "quote_verification", "budget_check"}
    if step.step_key in gate_keys and payload.status == "completed" and step.status == "blocked":
        raise HTTPException(
            status_code=409,
            detail=f"Cannot manually mark '{step.step_name}' complete while blocked by policy ({step.policy_ref}). Update the request/documents or complete the required exception approval first.",
        )
    # Enforce sequential dependencies: cannot start/complete a step while any prerequisite is incomplete
    if payload.status in {"in_progress", "completed"}:
        deps = json.loads(step.depends_on_json or "[]")
        if deps:
            incomplete = (
                db.query(WorkflowStep)
                .filter(WorkflowStep.id.in_(deps), WorkflowStep.status != "completed")
                .all()
            )
            if incomplete:
                names = ", ".join(f"{s.step_name} ({s.status})" for s in incomplete)
                raise HTTPException(
                    status_code=409,
                    detail=f"Cannot update '{step.step_name}' before prerequisite step(s) complete: {names}.",
                )
    prev = step.status
    now = datetime.utcnow()
    step.status = payload.status
    if payload.note:
        step.notes = payload.note
    if payload.status == "in_progress" and not step.work_started_at:
        step.work_started_at = now
    if payload.status == "completed":
        step.completed_at = now
        step.reason_for_waiting = None
    record_audit_event(
        db,
        request_id=step.request_id,
        actor_id=actor.id,
        actor_name=actor.name,
        actor_type="human",
        department_name=actor.department_name,
        action="department_step_updated",
        policy_ref=step.policy_ref,
        reason=payload.note or f"Step '{step.step_name}' updated from {prev} to {payload.status}.",
        previous_status=prev,
        new_status=payload.status,
        execution_result="success",
    )
    db.commit()
    return {"step_id": step.id, "status": step.status}
