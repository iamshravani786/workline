import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional
import httpx
from sqlalchemy.orm import Session
from .config import settings
from .models import AuditEvent, ExecutionLog, Notification


def record_audit_event(
    db: Session,
    *,
    request_id: Optional[str],
    actor_id: Optional[str],
    actor_name: str,
    actor_type: str,
    department_name: Optional[str],
    action: str,
    policy_ref: Optional[str],
    reason: str,
    previous_status: Optional[str] = None,
    new_status: Optional[str] = None,
    execution_result: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    timestamp: Optional[datetime] = None,
) -> AuditEvent:
    """Append-only audit event writer (P-10 Records)."""
    ev = AuditEvent(
        event_uid=f"EV-{uuid.uuid4().hex[:10].upper()}",
        request_id=request_id,
        timestamp=timestamp or datetime.utcnow(),
        actor_id=actor_id,
        actor_name=actor_name,
        actor_type=actor_type,
        department_name=department_name,
        action=action,
        policy_ref=policy_ref,
        reason=reason,
        previous_status=previous_status,
        new_status=new_status,
        execution_result=execution_result,
        metadata_json=json.dumps(metadata or {}, default=str),
    )
    db.add(ev)
    db.flush()
    return ev


def _append_local_tool_log(tool: str, payload: Dict[str, Any]) -> None:
    log_path = Path(settings.mock_tools_log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S"),
        "tool": tool,
        **payload,
    }
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def execute_mock_tool(
    db: Session,
    *,
    tool: str,
    payload: Dict[str, Any],
    idempotency_key: str,
    request_id: Optional[str] = None,
    workflow_step_id: Optional[str] = None,
    allow_retry_failed: bool = False,
) -> ExecutionLog:
    """
    Controlled mock tool execution service targeting mock_tools.py endpoints:
      POST /email  {"to", "subject", "body"}
      POST /notify {"to", "text"}
      POST /po     {"vendor", "amount", "approved_by"}
    Enforces duplicate-execution protection via unique idempotency_key.
    """
    if tool not in {"email", "notify", "po"}:
        raise ValueError(f"Unsupported mock tool: {tool}")

    existing = (
        db.query(ExecutionLog)
        .filter(ExecutionLog.idempotency_key == idempotency_key)
        .first()
    )
    if existing:
        if existing.status == "success":
            return existing
        if not allow_retry_failed:
            return existing

    # Enforce P-09 check matching mock_tools.py
    if tool == "po" and not payload.get("approved_by"):
        error_msg = "PO needs a named human approver (P-09)"
        log = existing or ExecutionLog(
            idempotency_key=idempotency_key,
            request_id=request_id,
            workflow_step_id=workflow_step_id,
            tool=tool,
            endpoint=f"{settings.mock_tools_url.rstrip('/')}/{tool}",
            payload_json=json.dumps(payload, default=str),
            status="failed",
            attempt_count=0,
        )
        log.attempt_count += 1
        log.status = "failed"
        log.error_message = error_msg
        log.response_json = json.dumps({"error": error_msg})
        log.executed_at = datetime.utcnow()
        if not existing:
            db.add(log)
        db.flush()
        return log

    endpoint = f"{settings.mock_tools_url.rstrip('/')}/{tool}"
    status = "failed"
    response_data: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None

    mode = settings.mock_tools_mode
    if mode in {"http", "http_with_local_log"}:
        try:
            with httpx.Client(timeout=0.25) as client:
                res = client.post(endpoint, json=payload)
                if res.status_code == 200:
                    status = "success"
                    response_data = res.json()
                else:
                    error_message = f"HTTP {res.status_code}: {res.text}"
        except Exception as exc:
            error_message = f"HTTP endpoint unreachable ({endpoint}): {exc}"
            if mode == "http_with_local_log":
                # Same local JSONL log contract as tools/mock_tools.py
                _append_local_tool_log(tool, payload)
                status = "success"
                response_data = {
                    "ok": True,
                    "mode": "local_jsonl_log",
                    "log_path": settings.mock_tools_log_path,
                }
                error_message = None
    elif mode == "local_log":
        _append_local_tool_log(tool, payload)
        status = "success"
        response_data = {
            "ok": True,
            "mode": "local_jsonl_log",
            "log_path": settings.mock_tools_log_path,
        }
    elif mode == "simulate_failure":
        status = "failed"
        error_message = "Simulated execution outage enabled in Settings for failure/retry testing."
    else:
        _append_local_tool_log(tool, payload)
        status = "success"
        response_data = {"ok": True, "mode": "local_jsonl_log"}

    if existing:
        existing.attempt_count += 1
        existing.status = status
        existing.payload_json = json.dumps(payload, default=str)
        existing.response_json = json.dumps(response_data, default=str) if response_data else None
        existing.error_message = error_message
        existing.executed_at = datetime.utcnow()
        log = existing
    else:
        log = ExecutionLog(
            idempotency_key=idempotency_key,
            request_id=request_id,
            workflow_step_id=workflow_step_id,
            tool=tool,
            endpoint=endpoint,
            payload_json=json.dumps(payload, default=str),
            response_json=json.dumps(response_data, default=str) if response_data else None,
            status=status,
            error_message=error_message,
            attempt_count=1,
            executed_at=datetime.utcnow(),
        )
        db.add(log)
    db.flush()
    return log


def send_notification(
    db: Session,
    *,
    request_id: Optional[str],
    recipient_id: Optional[str],
    recipient_name: str,
    channel: str,
    message: str,
    subject: Optional[str] = None,
    notification_type: str = "status_change",
    idempotency_key: str,
    workflow_step_id: Optional[str] = None,
    allow_retry_failed: bool = False,
) -> Notification:
    """Create a notification row and dispatch it via the mock execution tool."""
    payload = (
        {"to": recipient_name, "subject": subject or f"WORKLINE Notification ({request_id or 'System'})", "body": message}
        if channel == "email"
        else {"to": recipient_name, "text": message}
    )
    exec_log = execute_mock_tool(
        db,
        tool=channel,
        payload=payload,
        idempotency_key=idempotency_key,
        request_id=request_id,
        workflow_step_id=workflow_step_id,
        allow_retry_failed=allow_retry_failed,
    )
    # Reuse existing notification if same execution log already linked
    existing_notif = (
        db.query(Notification)
        .filter(Notification.execution_log_id == exec_log.id)
        .first()
    )
    if existing_notif:
        existing_notif.status = "sent" if exec_log.status == "success" else "failed"
        existing_notif.error_message = exec_log.error_message
        db.flush()
        return existing_notif

    notif = Notification(
        request_id=request_id,
        recipient_id=recipient_id,
        recipient_name=recipient_name,
        channel=channel,
        subject=subject,
        message=message,
        notification_type=notification_type,
        status="sent" if exec_log.status == "success" else "failed",
        error_message=exec_log.error_message,
        execution_log_id=exec_log.id,
        created_at=datetime.utcnow(),
    )
    db.add(notif)
    db.flush()
    return notif
