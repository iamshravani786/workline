import csv
import io
import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session
from ..database import get_db
from ..execution import execute_mock_tool, record_audit_event
from ..models import AuditEvent, ExecutionLog

router = APIRouter(prefix="/api", tags=["audit"])


@router.get("/audit")
def list_audit_events(
    search: Optional[str] = Query(default=None),
    request_id: Optional[str] = Query(default=None),
    policy_ref: Optional[str] = Query(default=None),
    actor_type: Optional[str] = Query(default=None),
    limit: int = Query(default=200, le=1000),
    db: Session = Depends(get_db),
):
    q = db.query(AuditEvent)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(
            AuditEvent.event_uid.ilike(like),
            AuditEvent.request_id.ilike(like),
            AuditEvent.actor_name.ilike(like),
            AuditEvent.action.ilike(like),
            AuditEvent.reason.ilike(like),
            AuditEvent.policy_ref.ilike(like),
        ))
    if request_id:
        q = q.filter(AuditEvent.request_id == request_id)
    if policy_ref:
        q = q.filter(AuditEvent.policy_ref.ilike(f"%{policy_ref}%"))
    if actor_type:
        q = q.filter(AuditEvent.actor_type == actor_type)

    events = q.order_by(AuditEvent.timestamp.desc(), AuditEvent.id.desc()).limit(limit).all()
    return {
        "total": len(events),
        "items": [
            {
                "id": e.id,
                "event_uid": e.event_uid,
                "request_id": e.request_id,
                "timestamp": e.timestamp.isoformat() if e.timestamp else None,
                "actor_id": e.actor_id,
                "actor_name": e.actor_name,
                "actor_type": e.actor_type,
                "department_name": e.department_name,
                "action": e.action,
                "policy_ref": e.policy_ref,
                "reason": e.reason,
                "previous_status": e.previous_status,
                "new_status": e.new_status,
                "execution_result": e.execution_result,
            }
            for e in events
        ],
    }


@router.get("/audit/export")
def export_audit_csv(db: Session = Depends(get_db)):
    events = db.query(AuditEvent).order_by(AuditEvent.timestamp.desc(), AuditEvent.id.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Event ID", "Request ID", "Timestamp", "Actor", "Actor Type", "Department",
        "Action", "Policy Reference", "Reason", "Previous Status", "New Status", "Execution Result",
    ])
    for e in events:
        writer.writerow([
            e.event_uid, e.request_id or "", e.timestamp.isoformat() if e.timestamp else "",
            e.actor_name, e.actor_type, e.department_name or "", e.action,
            e.policy_ref or "", e.reason, e.previous_status or "", e.new_status or "", e.execution_result or "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=workline_audit_records.csv"},
    )


@router.get("/executions")
def list_execution_logs(
    request_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(ExecutionLog)
    if request_id:
        q = q.filter(ExecutionLog.request_id == request_id)
    if status:
        q = q.filter(ExecutionLog.status == status)
    logs = q.order_by(ExecutionLog.executed_at.desc(), ExecutionLog.id.desc()).limit(300).all()
    return {
        "total": len(logs),
        "items": [
            {
                "id": l.id,
                "idempotency_key": l.idempotency_key,
                "request_id": l.request_id,
                "tool": l.tool,
                "endpoint": l.endpoint,
                "payload": json.loads(l.payload_json),
                "response": json.loads(l.response_json) if l.response_json else None,
                "status": l.status,
                "error_message": l.error_message,
                "attempt_count": l.attempt_count,
                "executed_at": l.executed_at.isoformat() if l.executed_at else None,
            }
            for l in logs
        ],
    }


@router.post("/executions/{log_id}/retry")
def retry_execution(log_id: int, db: Session = Depends(get_db)):
    log = db.query(ExecutionLog).filter(ExecutionLog.id == log_id).first()
    if not log:
        raise HTTPException(status_code=404, detail="Execution log not found.")
    if log.status == "success":
        return {"id": log.id, "status": "success", "message": "Already succeeded; duplicate execution skipped."}
    retried = execute_mock_tool(
        db,
        tool=log.tool,
        payload=json.loads(log.payload_json),
        idempotency_key=log.idempotency_key,
        request_id=log.request_id,
        workflow_step_id=log.workflow_step_id,
        allow_retry_failed=True,
    )
    record_audit_event(
        db,
        request_id=log.request_id,
        actor_id="SYSTEM",
        actor_name="WORKLINE Execution Service",
        actor_type="system",
        department_name="Operations",
        action="execution_retried",
        policy_ref="P-10",
        reason=f"Retried mock tool '{log.tool}' (attempt #{retried.attempt_count}).",
        execution_result=retried.status,
    )
    db.commit()
    return {"id": retried.id, "status": retried.status, "attempt_count": retried.attempt_count, "error_message": retried.error_message}
