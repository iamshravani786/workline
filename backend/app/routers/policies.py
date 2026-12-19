from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Policy
from ..nlp import answer_policy_question

router = APIRouter(prefix="/api/policies", tags=["policies"])


class PolicyAskInput(BaseModel):
    question: str


@router.get("")
def list_policies(db: Session = Depends(get_db)):
    policies = db.query(Policy).order_by(Policy.id.asc()).all()
    return {
        "total": len(policies),
        "items": [
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "file_name": p.file_name,
                "content_md": p.content_md,
                "summary": p.summary,
            }
            for p in policies
        ],
    }


@router.post("/ask")
def ask_policy(payload: PolicyAskInput, db: Session = Depends(get_db)):
    return {"question": payload.question, "answer": answer_policy_question(db, payload.question)}
