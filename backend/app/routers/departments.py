from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Budget, BusinessRequest, Department, User, WorkflowStep

router = APIRouter(prefix="/api/departments", tags=["departments"])


@router.get("")
def list_departments(db: Session = Depends(get_db)):
    depts = db.query(Department).order_by(Department.id.asc()).all()
    users = {u.id: u for u in db.query(User).all()}
    budgets = {b.department_name: b for b in db.query(Budget).filter(Budget.fiscal_quarter == "2026Q4").all()}
    result = []
    for d in depts:
        b = budgets.get(d.name)
        head = users.get(d.head_employee_id)
        result.append({
            "id": d.id,
            "name": d.name,
            "head_employee_id": d.head_employee_id,
            "head_name": head.name if head else None,
            "budget": {
                "allocated_inr": b.allocated_inr,
                "spent_inr": b.spent_inr,
                "remaining_inr": b.remaining_inr,
            } if b else None,
        })
    return {"items": result}


@router.get("/desk")
def get_department_desk(
    department: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(WorkflowStep)
    if department and department != "All":
        q = q.filter(WorkflowStep.department_name == department)
    if status and status != "all":
        q = q.filter(WorkflowStep.status == status)
    steps = q.order_by(WorkflowStep.deadline_at.asc().nullslast(), WorkflowStep.created_at.desc()).all()
    reqs = {r.id: r for r in db.query(BusinessRequest).all()}
    items = []
    for s in steps:
        r = reqs.get(s.request_id)
        items.append({
            "id": s.id,
            "request_id": s.request_id,
            "subject": r.subject if r else s.request_id,
            "sender_name": r.sender_name if r else "",
            "amount_inr": r.total_amount_inr if r else None,
            "urgency": r.urgency if r else "normal",
            "step_name": s.step_name,
            "step_key": s.step_key,
            "department_name": s.department_name,
            "assigned_employee_id": s.assigned_employee_id,
            "assigned_employee_name": s.assigned_employee_name,
            "responsible_type": s.responsible_type,
            "status": s.status,
            "policy_ref": s.policy_ref,
            "required_action": s.required_action,
            "reason_for_waiting": s.reason_for_waiting,
            "notes": s.notes,
            "deadline_at": s.deadline_at.isoformat() if s.deadline_at else None,
            "completed_at": s.completed_at.isoformat() if s.completed_at else None,
        })
    return {"total": len(items), "items": items}
