from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..analytics import get_full_analytics, simulate_what_if
from ..database import get_db
from ..schemas import WhatIfInput

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("")
def analytics_dashboard(db: Session = Depends(get_db)):
    return get_full_analytics(db)


@router.post("/what-if")
def what_if(payload: WhatIfInput, db: Session = Depends(get_db)):
    return simulate_what_if(db, payload.stage_overrides)
