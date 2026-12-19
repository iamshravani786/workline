from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..auth import get_current_user, resolve_actor
from ..database import get_db
from ..execution import record_audit_event
from ..models import BusinessRequest, User, Vendor
from ..schemas import VendorApproveInput, VendorDocUpdateInput, VendorOnboardInput

router = APIRouter(prefix="/api/vendors", tags=["vendors"])


def _serialize_vendor(v: Vendor, db: Session, include_requests: bool = False) -> dict:
    users = {u.id: u for u in db.query(User).all()}
    related = db.query(BusinessRequest).filter(
        (BusinessRequest.vendor_id == v.id) | (BusinessRequest.vendor_name.ilike(v.name))
    ).order_by(BusinessRequest.received_at.desc()).all()
    data = {
        "id": v.id,
        "name": v.name,
        "category": v.category,
        "status": v.status,
        "note": v.note,
        "gst_certificate": v.gst_certificate,
        "pan_document": v.pan_document,
        "bank_proof": v.bank_proof,
        "procurement_approved_by": users[v.procurement_approved_by].name if v.procurement_approved_by in users else None,
        "finance_approved_by": users[v.finance_approved_by].name if v.finance_approved_by in users else None,
        "related_request_count": len(related),
    }
    if include_requests:
        data["related_requests"] = [
            {
                "id": r.id,
                "subject": r.subject,
                "sender_name": r.sender_name,
                "department_name": r.department_name,
                "total_amount_inr": r.total_amount_inr,
                "status": r.status,
                "received_at": r.received_at.isoformat() if r.received_at else None,
            }
            for r in related
        ]
    return data


@router.get("")
def list_vendors(db: Session = Depends(get_db)):
    vendors = db.query(Vendor).order_by(Vendor.id.asc()).all()
    return {"total": len(vendors), "items": [_serialize_vendor(v, db) for v in vendors]}


@router.get("/{vendor_id}")
def get_vendor(vendor_id: str, db: Session = Depends(get_db)):
    v = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Vendor not found.")
    return _serialize_vendor(v, db, include_requests=True)


@router.post("")
def create_vendor_onboarding(
    payload: VendorOnboardInput,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    if db.query(Vendor).filter(Vendor.name.ilike(payload.name.strip())).first():
        raise HTTPException(status_code=409, detail=f"Vendor '{payload.name}' already exists.")
    existing = db.query(Vendor).all()
    next_num = len(existing) + 1
    vid = f"V{next_num:02d}"
    v = Vendor(
        id=vid,
        name=payload.name.strip(),
        category=payload.category.strip(),
        status="pending_onboarding",
        note=payload.note or "Onboarding initiated; requires GST, PAN, bank proof, Procurement & Finance approval (P-03).",
        gst_certificate=payload.gst_certificate,
        pan_document=payload.pan_document,
        bank_proof=payload.bank_proof,
    )
    db.add(v)
    actor = current_user or (db.query(User).filter(User.id == payload.requester_id).first() if payload.requester_id else None)
    record_audit_event(
        db,
        request_id=None,
        actor_id=actor.id if actor else "SYSTEM",
        actor_name=actor.name if actor else "WORKLINE",
        actor_type="human" if actor else "system",
        department_name=actor.department_name if actor else "Procurement",
        action="vendor_onboarding_initiated",
        policy_ref="P-03, P-09",
        reason=f"Initiated onboarding for {v.name} (status: pending_onboarding).",
        new_status="pending_onboarding",
        execution_result="success",
    )
    db.commit()
    db.refresh(v)
    return _serialize_vendor(v, db, include_requests=True)


@router.patch("/{vendor_id}/documents")
def update_vendor_documents(
    vendor_id: str,
    payload: VendorDocUpdateInput,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    actor = resolve_actor(db, current_user, payload.actor_id, required=True)
    v = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Vendor not found.")
    if payload.gst_certificate is not None:
        v.gst_certificate = payload.gst_certificate
    if payload.pan_document is not None:
        v.pan_document = payload.pan_document
    if payload.bank_proof is not None:
        v.bank_proof = payload.bank_proof
    if payload.note is not None:
        v.note = payload.note
    record_audit_event(
        db,
        request_id=None,
        actor_id=actor.id,
        actor_name=actor.name,
        actor_type="human",
        department_name=actor.department_name,
        action="vendor_documents_updated",
        policy_ref="P-03",
        reason=f"Updated onboarding documents for {v.name} (GST={v.gst_certificate}, PAN={v.pan_document}, Bank={v.bank_proof}).",
        execution_result="success",
    )
    db.commit()
    db.refresh(v)
    return _serialize_vendor(v, db, include_requests=True)


@router.post("/{vendor_id}/approve")
def approve_vendor_onboarding(
    vendor_id: str,
    payload: VendorApproveInput,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    actor = resolve_actor(db, current_user, payload.actor_id, required=True)
    v = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Vendor not found.")
    if v.status == "blacklisted":
        raise HTTPException(status_code=403, detail="Blacklisted vendors cannot be approved through standard onboarding (P-03).")
    if not (v.gst_certificate and v.pan_document and v.bank_proof):
        missing = [n for n, ok in [("GST certificate", v.gst_certificate), ("PAN", v.pan_document), ("bank proof", v.bank_proof)] if not ok]
        raise HTTPException(status_code=409, detail=f"Cannot approve vendor: missing required documents ({', '.join(missing)}) per P-03.")

    if payload.stage == "procurement":
        if actor.department_name != "Procurement":
            raise HTTPException(status_code=403, detail="Only Procurement may grant Procurement onboarding approval (P-03).")
        v.procurement_approved_by = actor.id
    else:
        if actor.department_name != "Finance":
            raise HTTPException(status_code=403, detail="Only Finance may grant Finance onboarding approval (P-03).")
        v.finance_approved_by = actor.id

    prev_status = v.status
    if v.procurement_approved_by and v.finance_approved_by:
        v.status = "approved"
        v.note = f"Onboarded after GST, PAN, bank proof verification and Procurement + Finance approvals on {datetime.utcnow().date().isoformat()}."

    record_audit_event(
        db,
        request_id=None,
        actor_id=actor.id,
        actor_name=actor.name,
        actor_type="human",
        department_name=actor.department_name,
        action=f"vendor_onboarding_{payload.stage}_approved",
        policy_ref="P-03, P-09",
        reason=payload.reason or f"{payload.stage.title()} onboarding approval granted for {v.name}.",
        previous_status=prev_status,
        new_status=v.status,
        execution_result="success",
    )
    db.commit()
    db.refresh(v)
    return _serialize_vendor(v, db, include_requests=True)
