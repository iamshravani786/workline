from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..calendar_utils import parse_iso_datetime
from ..config import settings
from ..database import get_db
from ..models import Budget, User
from ..schemas import SettingsUpdateInput
from ..workflow_engine import run_sla_check

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings")
def get_settings():
    return {
        "app_name": settings.app_name,
        "tagline": settings.app_tagline,
        "environment": settings.environment,
        "world_date": settings.world_date,
        "mock_tools_url": settings.mock_tools_url,
        "mock_tools_mode": settings.mock_tools_mode,
        "mock_tools_log_path": settings.mock_tools_log_path,
        "llm_provider": settings.llm_provider,
        "llm_configured": bool(settings.llm_api_key and settings.llm_provider.lower() != "none"),
        "database_backend": "PostgreSQL" if settings.database_url.startswith("postgres") else "SQLite (local demo)",
        "demo_notice": "Employee identities and mock tool actions are simulated for demonstration. All policy checks, approvals, and audit records persist in the database.",
    }


@router.patch("/settings")
def update_settings(payload: SettingsUpdateInput):
    if payload.mock_tools_mode in {"http", "http_with_local_log", "local_log", "simulate_failure"}:
        settings.mock_tools_mode = payload.mock_tools_mode
    if payload.world_date:
        settings.world_date = payload.world_date
    if payload.llm_provider:
        settings.llm_provider = payload.llm_provider
    return get_settings()


@router.get("/users")
def list_users(db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.id.asc()).all()
    umap = {u.id: u.name for u in users}
    return {
        "total": len(users),
        "items": [
            {
                "id": u.id,
                "name": u.name,
                "email": u.email,
                "department_name": u.department_name,
                "role": u.role,
                "reports_to": u.reports_to,
                "reports_to_name": umap.get(u.reports_to),
                "on_leave_from": u.on_leave_from,
                "on_leave_to": u.on_leave_to,
                "delegate_id": u.delegate_id,
                "delegate_name": umap.get(u.delegate_id),
                "is_demo": u.is_demo,
            }
            for u in users
        ],
    }


@router.get("/budgets")
def list_budgets(db: Session = Depends(get_db)):
    budgets = db.query(Budget).order_by(Budget.department_name.asc()).all()
    return {
        "items": [
            {
                "department_name": b.department_name,
                "fiscal_quarter": b.fiscal_quarter,
                "allocated_inr": b.allocated_inr,
                "spent_inr": b.spent_inr,
                "remaining_inr": b.remaining_inr,
            }
            for b in budgets
        ]
    }


@router.post("/sla/run")
def trigger_sla_check(db: Session = Depends(get_db)):
    ref_dt = parse_iso_datetime(settings.world_date) or datetime.utcnow()
    return run_sla_check(db, ref_dt)
