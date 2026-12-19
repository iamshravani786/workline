from typing import Optional
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session
from .database import get_db
from .models import User


def get_current_user(
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """
    Demonstration role-based identity resolver.
    Accepts X-Demo-User-Id referencing a real employee from employees.csv.
    Returns None if unauthenticated/unspecified (read-only views remain accessible;
    mutating consequential endpoints require a valid named employee).
    """
    if not x_demo_user_id:
        return None
    user = db.query(User).filter(User.id == x_demo_user_id.strip()).first()
    if not user:
        raise HTTPException(status_code=401, detail=f"Unknown employee identity: {x_demo_user_id}")
    return user


def resolve_actor(
    db: Session,
    header_user: Optional[User],
    body_actor_id: Optional[str] = None,
    required: bool = True,
) -> Optional[User]:
    if body_actor_id:
        u = db.query(User).filter(User.id == body_actor_id.strip()).first()
        if not u:
            raise HTTPException(status_code=400, detail=f"Unknown employee ID: {body_actor_id}")
        return u
    if header_user:
        return header_user
    if required:
        raise HTTPException(
            status_code=403,
            detail="A named human employee identity is required for this action (P-09 Human Authorisation).",
        )
    return None
