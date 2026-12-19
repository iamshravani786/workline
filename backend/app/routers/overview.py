from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..calendar_utils import parse_iso_date
from ..config import settings
from ..database import get_db
from ..models import (
    Approval,
    AuditEvent,
    BusinessRequest,
    HistoricalCase,
    PolicyEvaluation,
    User,
    WorkflowInstance,
    WorkflowStep,
)

router = APIRouter(prefix="/api/overview", tags=["overview"])


@router.get("")
def get_overview(db: Session = Depends(get_db)):
    requests = db.query(BusinessRequest).all()
    workflows = db.query(WorkflowInstance).all()
    steps = db.query(WorkflowStep).all()
    approvals = db.query(Approval).all()
    users = {u.id: u for u in db.query(User).all()}
    ref_date = parse_iso_date(settings.world_date) or datetime.utcnow().date()

    total_requests = len(requests)
    awaiting_action = sum(1 for r in requests if r.status in {"new", "clarification_required", "on_hold", "waiting_approval", "in_progress"})
    active_workflows = sum(1 for w in workflows if w.status in {"in_progress", "waiting_approval", "waiting", "blocked", "ready_for_po"})
    pending_approvals_list = [a for a in approvals if a.status == "pending"]
    completed_requests = sum(1 for r in requests if r.status in {"completed", "answered"})
    rejected_requests = sum(1 for r in requests if r.status == "rejected")

    overdue_tasks = 0
    sla_breaches = 0
    for st in steps:
        if st.status in {"waiting", "blocked", "ready", "in_progress", "escalated"} and st.deadline_at:
            if st.deadline_at.date() < ref_date:
                overdue_tasks += 1
        if st.status == "escalated":
            sla_breaches += 1

    # Historical average duration (from imported 300 cases)
    hist_rows = db.query(HistoricalCase).all()
    if hist_rows:
        by_case = {}
        for h in hist_rows:
            c = by_case.setdefault(h.case_id, [h.became_ready_at, h.completed_at])
            if h.became_ready_at < c[0]:
                c[0] = h.became_ready_at
            if h.completed_at > c[1]:
                c[1] = h.completed_at
        durations = [(v[1] - v[0]).total_seconds() / 3600.0 for v in by_case.values()]
        avg_duration_hours = round(sum(durations) / len(durations), 1)
    else:
        avg_duration_hours = 0.0

    # A. Work in progress
    wip_requests = [
        {
            "id": r.id,
            "subject": r.subject,
            "sender_name": r.sender_name,
            "department_name": r.department_name,
            "vendor_name": r.vendor_name,
            "total_amount_inr": r.total_amount_inr,
            "status": r.status,
            "urgency": r.urgency,
            "received_at": r.received_at.isoformat() if r.received_at else None,
        }
        for r in sorted(requests, key=lambda x: x.received_at, reverse=True)
        if r.status in {"waiting_approval", "in_progress", "on_hold", "clarification_required"}
    ][:8]

    # B. Waiting for approval
    req_map = {r.id: r for r in requests}
    waiting_approvals = []
    for a in sorted(pending_approvals_list, key=lambda x: (x.request_id, x.sequence_order))[:8]:
        r = req_map.get(a.request_id)
        approver = users.get(a.assigned_approver_id)
        waiting_approvals.append({
            "approval_id": a.id,
            "request_id": a.request_id,
            "subject": r.subject if r else a.request_id,
            "amount_inr": r.total_amount_inr if r else None,
            "approval_type": a.approval_type,
            "assigned_approver_id": a.assigned_approver_id,
            "assigned_approver_name": approver.name if approver else "Unassigned",
            "policy_ref": a.policy_ref,
            "delegated_from_id": a.delegated_from_id,
            "escalated_from_id": a.escalated_from_id,
            "deadline_at": a.deadline_at.isoformat() if a.deadline_at else None,
            "is_escalated": a.is_escalated,
        })

    # C. Department activity
    dept_counts = {}
    for dname in ["Engineering", "IT", "Finance", "Procurement", "HR", "Operations", "Admin", "Management"]:
        dept_counts[dname] = {"department": dname, "active": 0, "blocked": 0, "waiting": 0, "completed": 0}
    for st in steps:
        bucket = dept_counts.setdefault(st.department_name, {"department": st.department_name, "active": 0, "blocked": 0, "waiting": 0, "completed": 0})
        if st.status == "completed":
            bucket["completed"] += 1
        elif st.status == "blocked":
            bucket["blocked"] += 1
            bucket["active"] += 1
        elif st.status in {"waiting", "ready", "in_progress", "escalated"}:
            bucket["waiting"] += 1
            bucket["active"] += 1

    # D. Recent activity (actual audit events)
    recent_events = [
        {
            "event_uid": e.event_uid,
            "request_id": e.request_id,
            "timestamp": e.timestamp.isoformat() if e.timestamp else None,
            "actor_name": e.actor_name,
            "actor_type": e.actor_type,
            "department_name": e.department_name,
            "action": e.action,
            "policy_ref": e.policy_ref,
            "reason": e.reason,
            "new_status": e.new_status,
        }
        for e in db.query(AuditEvent).order_by(AuditEvent.timestamp.desc(), AuditEvent.id.desc()).limit(10).all()
    ]

    # E. Attention required (blocked, missing docs, blacklisted vendor, clarification, split)
    attention = []
    failed_evals = db.query(PolicyEvaluation).filter(PolicyEvaluation.result.in_(["Failed", "Requires Clarification"])).all()
    seen_req_policy = set()
    for ev in failed_evals:
        key = (ev.request_id, ev.policy_code)
        if key in seen_req_policy:
            continue
        seen_req_policy.add(key)
        r = req_map.get(ev.request_id)
        if not r:
            continue
        attention.append({
            "request_id": ev.request_id,
            "subject": r.subject,
            "department_name": r.department_name,
            "policy_code": ev.policy_code,
            "severity": "danger" if ev.result == "Failed" else "warning",
            "issue": ev.evidence,
            "required_action": ev.required_action,
            "status": r.status,
        })
    attention = attention[:10]

    # F. Process performance (live from historical_cases aggregated monthly)
    monthly = {}
    if hist_rows:
        case_meta = {}
        for h in hist_rows:
            cm = case_meta.setdefault(h.case_id, {"start": h.became_ready_at, "end": h.completed_at, "wait": 0.0, "int_wait": 0.0})
            if h.became_ready_at < cm["start"]:
                cm["start"] = h.became_ready_at
            if h.completed_at > cm["end"]:
                cm["end"] = h.completed_at
            cm["wait"] += h.wait_hours
            if not h.is_external:
                cm["int_wait"] += h.wait_hours
        for cm in case_meta.values():
            m = cm["start"].strftime("%Y-%m")
            bucket = monthly.setdefault(m, {"month": m, "cases": 0, "dur_sum": 0.0, "wait_sum": 0.0})
            bucket["cases"] += 1
            bucket["dur_sum"] += (cm["end"] - cm["start"]).total_seconds() / 3600.0
            bucket["wait_sum"] += cm["int_wait"]
    performance_trend = [
        {
            "month": k,
            "cases": v["cases"],
            "avg_duration_hours": round(v["dur_sum"] / v["cases"], 1),
            "avg_internal_wait_hours": round(v["wait_sum"] / v["cases"], 1),
        }
        for k, v in sorted(monthly.items())
    ]

    return {
        "kpis": {
            "total_requests": total_requests,
            "awaiting_action": awaiting_action,
            "active_workflows": active_workflows,
            "pending_approvals": len(pending_approvals_list),
            "completed_requests": completed_requests,
            "rejected_requests": rejected_requests,
            "overdue_tasks": overdue_tasks,
            "sla_breaches": sla_breaches,
            "avg_workflow_duration_hours": avg_duration_hours,
        },
        "work_in_progress": wip_requests,
        "waiting_for_approval": waiting_approvals,
        "department_activity": list(dept_counts.values()),
        "recent_activity": recent_events,
        "attention_required": attention,
        "process_performance": performance_trend,
    }
