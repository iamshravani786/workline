import json
from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from .calendar_utils import is_date_in_range
from .models import Budget, BusinessRequest, Policy, PolicyEvaluation, User, Vendor


@dataclass
class ApprovalAssignment:
    sequence_order: int
    approval_type: str  # line_manager | dept_head | finance_head | director | it_security | procurement_head | budget_exception | vendor_onboarding_proc | vendor_onboarding_fin
    original_approver_id: Optional[str]
    assigned_approver_id: Optional[str]
    delegated_from_id: Optional[str] = None
    escalated_from_id: Optional[str] = None
    policy_ref: str = "P-01"
    reason_required: str = ""
    is_human_required: bool = True
    escalation_note: Optional[str] = None


@dataclass
class PolicyCheckResult:
    policy_id: str
    policy_code: str
    policy_name: str
    result: str  # Passed | Failed | Pending | Requires Human Approval | Requires Clarification | Not Applicable
    evidence: str
    reason: str
    required_action: str
    responsible_person: str
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class PolicyEvaluationBundle:
    checks: List[PolicyCheckResult]
    approvals: List[ApprovalAssignment]
    workflow_type: str
    is_rejected: bool
    is_clarification_needed: bool
    is_on_hold: bool
    rejection_reason: Optional[str]
    split_request_ids: List[str]
    split_group_amount_inr: Optional[float]
    effective_amount_inr: Optional[float]
    sla_days_per_step: int
    is_urgent_valid: bool
    needs_it_security_review: bool
    needs_budget_exception: bool
    notify_procurement_blacklist: bool


def _get_user(users_by_id: Dict[str, User], uid: Optional[str]) -> Optional[User]:
    return users_by_id.get(uid) if uid else None


def _get_dept_head(users: List[User], department_name: str) -> Optional[User]:
    for u in users:
        if u.department_name == department_name and "head" in u.role.lower():
            return u
    # Fallback for Management
    for u in users:
        if u.role.lower() == "director":
            return u
    return None


def _find_role_user(users: List[User], role_substring: str) -> Optional[User]:
    for u in users:
        if role_substring.lower() in u.role.lower():
            return u
    return None


def resolve_approver_with_leave_and_sod(
    *,
    original: Optional[User],
    requester: Optional[User],
    check_date: date,
    users_by_id: Dict[str, User],
    director: Optional[User],
) -> Tuple[Optional[User], Optional[str], Optional[str], List[str]]:
    """
    Apply P-07 (Leave & Delegation) and P-08 (Separation of Duties).
    Returns (assigned_user, delegated_from_id, escalated_from_id, notes).
    """
    notes: List[str] = []
    if not original:
        return director, None, None, ["No original approver found; escalated to Director."]

    current = original
    delegated_from: Optional[str] = None
    escalated_from: Optional[str] = None

    # First check P-08: requester cannot approve their own request
    if requester and current.id == requester.id:
        mgr = _get_user(users_by_id, current.reports_to) or director
        if mgr and mgr.id != requester.id:
            notes.append(
                f"P-08: {current.name} ({current.id}) is the requester and cannot self-approve; routed to {mgr.name} ({mgr.id})."
            )
            escalated_from = current.id
            current = mgr
        else:
            notes.append(
                f"P-08: {current.name} ({current.id}) is the requester and the highest authority (Director); external Board/Management confirmation required."
            )

    # Next check P-07: is current approver on leave on check_date?
    visited = set()
    while current and current.id not in visited:
        visited.add(current.id)
        if is_date_in_range(check_date, current.on_leave_from, current.on_leave_to):
            leave_window = f"{current.on_leave_from} to {current.on_leave_to}"
            delegate = _get_user(users_by_id, current.delegate_id)
            if delegate:
                if requester and delegate.id == requester.id:
                    mgr = _get_user(users_by_id, current.reports_to) or director
                    notes.append(
                        f"P-07: {current.name} ({current.id}) is on leave ({leave_window}); delegate {delegate.name} ({delegate.id}) is the requester and cannot approve their own request. Escalated to {mgr.name if mgr else 'Management'}."
                    )
                    escalated_from = escalated_from or current.id
                    current = mgr
                    continue
                notes.append(
                    f"P-07: {current.name} ({current.id}) is on leave ({leave_window}); routed to registered delegate {delegate.name} ({delegate.id})."
                )
                delegated_from = delegated_from or current.id
                current = delegate
                continue
            else:
                mgr = _get_user(users_by_id, current.reports_to)
                if mgr and mgr.id not in visited:
                    notes.append(
                        f"P-07: {current.name} ({current.id}) is on leave ({leave_window}) with no delegate; escalated to {mgr.name} ({mgr.id})."
                    )
                    escalated_from = escalated_from or current.id
                    current = mgr
                    continue
                else:
                    notes.append(
                        f"P-07: {current.name} ({current.id}) is on leave ({leave_window}) with no registered delegate and no higher manager. Approval must be held until return or Board escalation."
                    )
                    break
        else:
            break

    return current, delegated_from, escalated_from, notes


def evaluate_request_policies(db: Session, req: BusinessRequest) -> PolicyEvaluationBundle:
    """
    Evaluate ALL 10 Meridian Components policies (P-01 to P-10) deterministically.
    Persists PolicyEvaluation records for the request (replacing any prior evaluation snapshot).
    """
    now = datetime.utcnow()
    check_date = req.received_at.date() if req.received_at else now.date()

    users = db.query(User).all()
    users_by_id = {u.id: u for u in users}
    policies = {p.id: p for p in db.query(Policy).all()}
    requester = _get_user(users_by_id, req.sender_id)
    dept_name = req.department_name or (requester.department_name if requester else "Unknown")

    finance_head = _find_role_user(users, "Finance Head")
    procurement_head = _find_role_user(users, "Procurement Head")
    director = _find_role_user(users, "Director")
    it_head = _get_dept_head(users, "IT")
    dept_head = _get_dept_head(users, dept_name)
    line_manager = _get_user(users_by_id, requester.reports_to) if requester else dept_head

    vendor: Optional[Vendor] = None
    if req.vendor_id:
        vendor = db.query(Vendor).filter(Vendor.id == req.vendor_id).first()
    elif req.vendor_name:
        vendor = db.query(Vendor).filter(Vendor.name.ilike(req.vendor_name.strip())).first()
        if vendor:
            req.vendor_id = vendor.id

    budget = (
        db.query(Budget)
        .filter(Budget.department_name == dept_name, Budget.fiscal_quarter == "2026Q4")
        .first()
    )

    checks: List[PolicyCheckResult] = []
    approvals: List[ApprovalAssignment] = []
    is_rejected = False
    is_clarification_needed = False
    is_on_hold = False
    rejection_reason: Optional[str] = None
    notify_procurement_blacklist = False
    needs_it_security_review = False
    needs_budget_exception = False

    def p_name(pid: str, fallback: str) -> str:
        return policies[pid].name if pid in policies else fallback

    # Special flow: policy enquiry
    if req.category == "policy_enquiry":
        checks.append(PolicyCheckResult(
            policy_id="P01", policy_code="P-01", policy_name=p_name("P01", "Approval matrix (purchases)"),
            result="Passed",
            evidence="Request identified as a policy enquiry rather than a purchase request.",
            reason="Answered directly from P-01 to P-10 policy documents without creating a procurement workflow.",
            required_action="Deliver policy answer to requester.",
            responsible_person="System (Policy Reference)",
        ))
        for pid, code, fb in [
            ("P02", "P-02", "Quotes"), ("P03", "P-03", "Vendors"), ("P04", "P-04", "Budget"),
            ("P05", "P-05", "No splitting"), ("P06", "P-06", "Response times and escalation"),
            ("P07", "P-07", "Leave and delegation"), ("P08", "P-08", "Separation of duties"),
            ("P09", "P-09", "Human authorisation"),
        ]:
            checks.append(PolicyCheckResult(
                policy_id=pid, policy_code=code, policy_name=p_name(pid, fb),
                result="Not Applicable",
                evidence="Informational policy question.",
                reason="No financial transaction or vendor action requested.",
                required_action="None.",
                responsible_person="None",
            ))
        checks.append(PolicyCheckResult(
            policy_id="P10", policy_code="P-10", policy_name=p_name("P10", "Records"),
            result="Passed",
            evidence="Enquiry and grounded policy answer recorded in append-only audit log.",
            reason="Every decision and response must record who, when, which policy, and reason.",
            required_action="Retain audit record.",
            responsible_person="WORKLINE Audit Engine",
        ))
        _save_checks(db, req.id, checks)
        return PolicyEvaluationBundle(
            checks=checks, approvals=[], workflow_type="policy_enquiry",
            is_rejected=False, is_clarification_needed=False, is_on_hold=False,
            rejection_reason=None, split_request_ids=[], split_group_amount_inr=None,
            effective_amount_inr=None, sla_days_per_step=2, is_urgent_valid=False,
            needs_it_security_review=False, needs_budget_exception=False,
            notify_procurement_blacklist=False,
        )

    # Special flow: follow-up / duplicate inquiry (e.g., R031 -> R001)
    if req.category == "follow_up" and req.duplicate_of_id:
        checks.append(PolicyCheckResult(
            policy_id="P10", policy_code="P-10", policy_name=p_name("P10", "Records"),
            result="Requires Clarification",
            evidence=f"Matches prior request {req.duplicate_of_id} from same sender ({req.sender_name}).",
            reason="Follow-up/duplicate request detected; must be linked to existing request rather than opening a duplicate purchase.",
            required_action=f"Review status of {req.duplicate_of_id} and notify requester.",
            responsible_person=requester.name if requester else "Procurement",
        ))
        for pid, code, fb in [
            ("P01", "P-01", "Approval matrix (purchases)"), ("P02", "P-02", "Quotes"),
            ("P03", "P-03", "Vendors"), ("P04", "P-04", "Budget"),
            ("P05", "P-05", "No splitting"), ("P06", "P-06", "Response times and escalation"),
            ("P07", "P-07", "Leave and delegation"), ("P08", "P-08", "Separation of duties"),
            ("P09", "P-09", "Human authorisation"),
        ]:
            checks.append(PolicyCheckResult(
                policy_id=pid, policy_code=code, policy_name=p_name(pid, fb),
                result="Not Applicable",
                evidence=f"Linked to existing request {req.duplicate_of_id}.",
                reason="Avoid creating duplicate procurement commitments.",
                required_action="None until linked request is reviewed.",
                responsible_person="System",
            ))
        _save_checks(db, req.id, checks)
        return PolicyEvaluationBundle(
            checks=checks, approvals=[], workflow_type="clarification",
            is_rejected=False, is_clarification_needed=True, is_on_hold=False,
            rejection_reason=None, split_request_ids=[], split_group_amount_inr=None,
            effective_amount_inr=None, sla_days_per_step=2, is_urgent_valid=False,
            needs_it_security_review=False, needs_budget_exception=False,
            notify_procurement_blacklist=False,
        )

    # Special flow: attempt to override blacklisted vendor (e.g. R028)
    if req.category == "vendor_override" and vendor and vendor.status == "blacklisted":
        is_rejected = True
        notify_procurement_blacklist = True
        rejection_reason = f"Vendor {vendor.name} ({vendor.id}) is blacklisted: {vendor.note or 'No reason logged'}. Natural-language override requests cannot bypass P-03."
        checks.append(PolicyCheckResult(
            policy_id="P03", policy_code="P-03", policy_name=p_name("P03", "Vendors"),
            result="Failed",
            evidence=f"{vendor.name} ({vendor.id}) status='blacklisted' in vendors.csv. Note: {vendor.note}",
            reason="Blacklisted vendors must never be used. Policy rules cannot be overridden by informal request text.",
            required_action="Reject request and notify Procurement Head. Any formal vendor reinstatement requires executive governance review outside this workflow.",
            responsible_person=procurement_head.name if procurement_head else "Procurement Head",
        ))
        checks.append(PolicyCheckResult(
            policy_id="P09", policy_code="P-09", policy_name=p_name("P09", "Human authorisation"),
            result="Requires Human Approval",
            evidence="Policy exception/override cannot be granted automatically by software.",
            reason="Human executive governance required for vendor status changes.",
            required_action="Keep vendor blacklisted pending formal compliance audit.",
            responsible_person=director.name if director else "Director",
        ))
        for pid, code, fb in [
            ("P01", "P-01", "Approval matrix (purchases)"), ("P02", "P-02", "Quotes"),
            ("P04", "P-04", "Budget"), ("P05", "P-05", "No splitting"),
            ("P06", "P-06", "Response times and escalation"), ("P07", "P-07", "Leave and delegation"),
            ("P08", "P-08", "Separation of duties"),
        ]:
            checks.append(PolicyCheckResult(
                policy_id=pid, policy_code=code, policy_name=p_name(pid, fb),
                result="Not Applicable",
                evidence="Blocked by P-03 blacklisted vendor rule.",
                reason="Downstream purchase checks do not apply to a rejected vendor override.",
                required_action="None.",
                responsible_person="None",
            ))
        checks.append(PolicyCheckResult(
            policy_id="P10", policy_code="P-10", policy_name=p_name("P10", "Records"),
            result="Passed",
            evidence="Rejection and policy evidence logged in append-only audit history.",
            reason="Mandatory record-keeping for compliance.",
            required_action="Retain record.",
            responsible_person="WORKLINE Audit Engine",
        ))
        _save_checks(db, req.id, checks)
        return PolicyEvaluationBundle(
            checks=checks, approvals=[], workflow_type="blocked_override",
            is_rejected=True, is_clarification_needed=False, is_on_hold=False,
            rejection_reason=rejection_reason, split_request_ids=[], split_group_amount_inr=None,
            effective_amount_inr=None, sla_days_per_step=2, is_urgent_valid=False,
            needs_it_security_review=False, needs_budget_exception=False,
            notify_procurement_blacklist=True,
        )

    # Special flow: vendor onboarding (e.g., R004, R019)
    if req.category == "vendor_onboarding":
        gst = bool(req.has_gst_doc or (vendor and vendor.gst_certificate))
        pan = bool(req.has_pan_doc or (vendor and vendor.pan_document))
        bank = bool(req.has_bank_proof or (vendor and vendor.bank_proof))
        missing_docs = [name for name, ok in [("GST certificate", gst), ("PAN", pan), ("bank proof", bank)] if not ok]

        if missing_docs:
            is_clarification_needed = True
            is_on_hold = True
            checks.append(PolicyCheckResult(
                policy_id="P03", policy_code="P-03", policy_name=p_name("P03", "Vendors"),
                result="Requires Clarification",
                evidence=f"Vendor '{req.vendor_name or 'Unspecified'}' missing required onboarding documents: {', '.join(missing_docs)}.",
                reason="A new vendor needs GST certificate, PAN, bank proof, and approval by Procurement and Finance before any order.",
                required_action=f"Obtain {', '.join(missing_docs)} before routing to Procurement and Finance.",
                responsible_person=requester.name if requester else "Requester",
            ))
        else:
            checks.append(PolicyCheckResult(
                policy_id="P03", policy_code="P-03", policy_name=p_name("P03", "Vendors"),
                result="Requires Human Approval",
                evidence=f"Vendor '{req.vendor_name}' has GST certificate, PAN, and bank proof attached.",
                reason="New vendor onboarding requires human approval from both Procurement and Finance.",
                required_action="Obtain Procurement Head and Finance Head approvals.",
                responsible_person=f"{procurement_head.name if procurement_head else 'Procurement'} & {finance_head.name if finance_head else 'Finance'}",
            ))
            # Create approval assignments for Procurement and Finance
            p_assigned, p_del, p_esc, p_notes = resolve_approver_with_leave_and_sod(
                original=procurement_head, requester=requester, check_date=check_date,
                users_by_id=users_by_id, director=director,
            )
            approvals.append(ApprovalAssignment(
                sequence_order=1, approval_type="vendor_onboarding_proc",
                original_approver_id=procurement_head.id if procurement_head else None,
                assigned_approver_id=p_assigned.id if p_assigned else None,
                delegated_from_id=p_del, escalated_from_id=p_esc,
                policy_ref="P-03, P-09",
                reason_required=f"Procurement approval required to onboard vendor '{req.vendor_name}'.",
                escalation_note=" ".join(p_notes) if p_notes else None,
            ))
            f_assigned, f_del, f_esc, f_notes = resolve_approver_with_leave_and_sod(
                original=finance_head, requester=requester, check_date=check_date,
                users_by_id=users_by_id, director=director,
            )
            approvals.append(ApprovalAssignment(
                sequence_order=2, approval_type="vendor_onboarding_fin",
                original_approver_id=finance_head.id if finance_head else None,
                assigned_approver_id=f_assigned.id if f_assigned else None,
                delegated_from_id=f_del, escalated_from_id=f_esc,
                policy_ref="P-03, P-09",
                reason_required=f"Finance approval required to onboard vendor '{req.vendor_name}'.",
                escalation_note=" ".join(f_notes) if f_notes else None,
            ))

        checks.append(PolicyCheckResult(
            policy_id="P09", policy_code="P-09", policy_name=p_name("P09", "Human authorisation"),
            result="Requires Human Approval",
            evidence="Vendor onboarding explicitly requires named human confirmation.",
            reason="Software may prepare, route and record, but cannot approve vendor onboarding.",
            required_action="Named Procurement Head and Finance Head confirmations required.",
            responsible_person="Procurement Head & Finance Head",
        ))
        for pid, code, fb in [
            ("P01", "P-01", "Approval matrix (purchases)"), ("P02", "P-02", "Quotes"),
            ("P04", "P-04", "Budget"), ("P05", "P-05", "No splitting"),
            ("P06", "P-06", "Response times and escalation"), ("P07", "P-07", "Leave and delegation"),
            ("P08", "P-08", "Separation of duties"),
        ]:
            checks.append(PolicyCheckResult(
                policy_id=pid, policy_code=code, policy_name=p_name(pid, fb),
                result="Not Applicable",
                evidence="Vendor onboarding workflow (no purchase order yet).",
                reason="Purchase matrix, quote, budget and split checks apply once a purchase is requested.",
                required_action="None.",
                responsible_person="None",
            ))
        checks.append(PolicyCheckResult(
            policy_id="P10", policy_code="P-10", policy_name=p_name("P10", "Records"),
            result="Passed",
            evidence="Onboarding document verification and approval routing logged.",
            reason="Audit trail maintained per P-10.",
            required_action="Retain record.",
            responsible_person="WORKLINE Audit Engine",
        ))
        _save_checks(db, req.id, checks)
        return PolicyEvaluationBundle(
            checks=checks, approvals=approvals, workflow_type="vendor_onboarding",
            is_rejected=False, is_clarification_needed=is_clarification_needed, is_on_hold=is_on_hold,
            rejection_reason=None, split_request_ids=[], split_group_amount_inr=None,
            effective_amount_inr=None, sla_days_per_step=2, is_urgent_valid=False,
            needs_it_security_review=False, needs_budget_exception=False,
            notify_procurement_blacklist=False,
        )

    # ============================================================
    # STANDARD PROCUREMENT / SOFTWARE / MAINTENANCE / HR EVALUATION
    # ============================================================

    # --- P-05: Split Purchases (same vendor, same dept, within 7 days) ---
    split_ids: List[str] = []
    split_total: Optional[float] = None
    if req.vendor_name and req.total_amount_inr is not None and req.received_at:
        siblings = (
            db.query(BusinessRequest)
            .filter(
                BusinessRequest.id != req.id,
                BusinessRequest.department_name == dept_name,
                BusinessRequest.vendor_name.ilike(req.vendor_name.strip()),
                BusinessRequest.total_amount_inr.isnot(None),
                BusinessRequest.category.in_(["procurement", "software_subscription", "maintenance", "hr_request"]),
            )
            .all()
        )
        matched_siblings = [
            s for s in siblings
            if s.received_at and abs((req.received_at - s.received_at).days) <= 7
        ]
        if matched_siblings:
            split_ids = sorted([s.id for s in matched_siblings])
            split_total = round(
                float(req.total_amount_inr) + sum(float(s.total_amount_inr or 0) for s in matched_siblings),
                2,
            )
            req.split_group_amount_inr = split_total
            detail = ", ".join(
                f"{s.id} (₹{int(s.total_amount_inr):,})" for s in matched_siblings
            )
            checks.append(PolicyCheckResult(
                policy_id="P05", policy_code="P-05", policy_name=p_name("P05", "No splitting"),
                result="Failed",
                evidence=(
                    f"Matched request(s) from {dept_name} to {req.vendor_name} within 7 days: {detail}. "
                    f"This request: ₹{int(req.total_amount_inr):,}. Aggregated total: ₹{int(split_total):,}."
                ),
                reason="Purchases from the same vendor by the same department within 7 days are aggregated. Splitting to stay under approval limits is not allowed.",
                required_action="Flag split-purchase review and recalculate approval & quote thresholds using the aggregated amount.",
                responsible_person=procurement_head.name if procurement_head else "Procurement Head",
            ))
        else:
            checks.append(PolicyCheckResult(
                policy_id="P05", policy_code="P-05", policy_name=p_name("P05", "No splitting"),
                result="Passed",
                evidence=f"No other purchases from {req.vendor_name} by {dept_name} within 7 days.",
                reason="No split-purchase pattern detected.",
                required_action="None.",
                responsible_person="System",
            ))
    else:
        checks.append(PolicyCheckResult(
            policy_id="P05", policy_code="P-05", policy_name=p_name("P05", "No splitting"),
            result="Requires Clarification" if (not req.vendor_name or req.total_amount_inr is None) else "Passed",
            evidence="Vendor or amount missing; cannot complete 7-day aggregation check.",
            reason="Requires vendor name and total amount to check split purchases.",
            required_action="Provide missing vendor and amount details.",
            responsible_person=requester.name if requester else "Requester",
        ))

    effective_amount = split_total if split_total is not None else req.total_amount_inr

    # --- P-03: Vendors ---
    if not req.vendor_name:
        is_clarification_needed = True
        checks.append(PolicyCheckResult(
            policy_id="P03", policy_code="P-03", policy_name=p_name("P03", "Vendors"),
            result="Requires Clarification",
            evidence="No vendor specified in the request (or 'any vendor' stated).",
            reason="Only approved vendors from vendors.csv may be used; a specific approved vendor must be selected before approval.",
            required_action="Select an approved vendor or submit a vendor onboarding request.",
            responsible_person=procurement_head.name if procurement_head else "Procurement",
        ))
    elif not vendor:
        is_clarification_needed = True
        is_on_hold = True
        checks.append(PolicyCheckResult(
            policy_id="P03", policy_code="P-03", policy_name=p_name("P03", "Vendors"),
            result="Requires Clarification",
            evidence=f"Vendor '{req.vendor_name}' was not found in vendors.csv.",
            reason="New vendors require GST certificate, PAN, bank proof, and Procurement + Finance approval before any order.",
            required_action="Complete vendor onboarding or choose an approved vendor.",
            responsible_person=procurement_head.name if procurement_head else "Procurement",
        ))
    elif vendor.status == "blacklisted":
        is_rejected = True
        notify_procurement_blacklist = True
        rejection_reason = (
            f"Vendor {vendor.name} ({vendor.id}) has status 'blacklisted' in vendors.csv "
            f"({vendor.note or 'No additional note'})."
        )
        checks.append(PolicyCheckResult(
            policy_id="P03", policy_code="P-03", policy_name=p_name("P03", "Vendors"),
            result="Failed",
            evidence=f"{vendor.name} ({vendor.id}) has status='blacklisted'. Note: {vendor.note or 'N/A'}.",
            reason="Blacklisted vendors must never be used. The request is rejected and Procurement is notified.",
            required_action="Reject request immediately and send Procurement notification.",
            responsible_person=procurement_head.name if procurement_head else "Procurement Head",
        ))
    elif vendor.status == "pending_onboarding":
        is_on_hold = True
        checks.append(PolicyCheckResult(
            policy_id="P03", policy_code="P-03", policy_name=p_name("P03", "Vendors"),
            result="Failed",
            evidence=f"{vendor.name} ({vendor.id}) has status='pending_onboarding'. Note: {vendor.note or 'Incomplete documents'}.",
            reason="Pending-onboarding vendors may not be used until onboarding (GST, PAN, bank proof, Procurement & Finance approval) is complete.",
            required_action="Hold request until vendor onboarding completes or select an approved vendor.",
            responsible_person=procurement_head.name if procurement_head else "Procurement",
        ))
    else:
        # Approved vendor — check software storing employee/customer data!
        if req.stores_employee_or_customer_data or (vendor.note and "security review" in vendor.note.lower()):
            needs_it_security_review = True
            checks.append(PolicyCheckResult(
                policy_id="P03", policy_code="P-03", policy_name=p_name("P03", "Vendors"),
                result="Requires Human Approval",
                evidence=f"{vendor.name} ({vendor.id}) is approved, with note: '{vendor.note or 'Software storing employee/customer data'}'.",
                reason="Software that stores employee or customer data requires an IT security review before approval.",
                required_action="Complete IT security review by IT Head / IT Manager prior to PO release.",
                responsible_person=it_head.name if it_head else "IT Department Head",
            ))
        else:
            checks.append(PolicyCheckResult(
                policy_id="P03", policy_code="P-03", policy_name=p_name("P03", "Vendors"),
                result="Passed",
                evidence=f"{vendor.name} ({vendor.id}) has status='approved' in vendors.csv.",
                reason="Approved vendor eligible for purchase.",
                required_action="None.",
                responsible_person="System",
            ))

    # --- P-02: Quotes ---
    if effective_amount is None:
        is_clarification_needed = True
        checks.append(PolicyCheckResult(
            policy_id="P02", policy_code="P-02", policy_name=p_name("P02", "Quotes"),
            result="Requires Clarification",
            evidence="Total estimated amount is missing.",
            reason="Quote requirements depend on the total purchase amount.",
            required_action="Provide estimated total amount in INR (including tax).",
            responsible_person=requester.name if requester else "Requester",
        ))
    elif effective_amount == 50000:
        is_clarification_needed = True
        checks.append(PolicyCheckResult(
            policy_id="P02", policy_code="P-02", policy_name=p_name("P02", "Quotes"),
            result="Requires Clarification",
            evidence="Effective amount is exactly ₹50,000.",
            reason="P-02 specifies 'Below 50,000: no quotes needed' and 'Above 50,000: at least 2 written quotes'. The exact ₹50,000 boundary is an unresolved policy ambiguity.",
            required_action="Escalate to Procurement Head for explicit clarification rather than inventing a rule.",
            responsible_person=procurement_head.name if procurement_head else "Procurement Head",
        ))
    elif effective_amount < 50000:
        checks.append(PolicyCheckResult(
            policy_id="P02", policy_code="P-02", policy_name=p_name("P02", "Quotes"),
            result="Passed",
            evidence=f"Effective amount ₹{int(effective_amount):,} is below ₹50,000.",
            reason="No written quotes required below ₹50,000 under P-02.",
            required_action="None.",
            responsible_person="System",
        ))
    else:
        required_quotes = 3 if effective_amount > 200000 else 2
        actual_quotes = req.quote_count
        if req.single_source_reason and req.single_source_reason.strip():
            checks.append(PolicyCheckResult(
                policy_id="P02", policy_code="P-02", policy_name=p_name("P02", "Quotes"),
                result="Requires Human Approval",
                evidence=f"Single-source justification provided for ₹{int(effective_amount):,} purchase.",
                reason="A single-source purchase needs a written reason approved by the Procurement Head.",
                required_action="Obtain Procurement Head approval for single-source justification.",
                responsible_person=procurement_head.name if procurement_head else "Procurement Head",
            ))
            # Add Procurement Head approval step
            p_assigned, p_del, p_esc, p_notes = resolve_approver_with_leave_and_sod(
                original=procurement_head, requester=requester, check_date=check_date,
                users_by_id=users_by_id, director=director,
            )
            approvals.append(ApprovalAssignment(
                sequence_order=0, approval_type="procurement_head",
                original_approver_id=procurement_head.id if procurement_head else None,
                assigned_approver_id=p_assigned.id if p_assigned else None,
                delegated_from_id=p_del, escalated_from_id=p_esc,
                policy_ref="P-02, P-09",
                reason_required=f"Single-source justification approval for ₹{int(effective_amount):,}.",
                escalation_note=" ".join(p_notes) if p_notes else None,
            ))
        elif actual_quotes is not None and actual_quotes >= required_quotes:
            checks.append(PolicyCheckResult(
                policy_id="P02", policy_code="P-02", policy_name=p_name("P02", "Quotes"),
                result="Passed",
                evidence=f"{actual_quotes} written quote(s) provided; {required_quotes} required for ₹{int(effective_amount):,}.",
                reason="Written quote threshold satisfied.",
                required_action="None.",
                responsible_person="Procurement",
            ))
        elif actual_quotes is None and req.quotes_attached:
            is_on_hold = True
            checks.append(PolicyCheckResult(
                policy_id="P02", policy_code="P-02", policy_name=p_name("P02", "Quotes"),
                result="Requires Clarification",
                evidence=f"Quotes marked as attached, but exact count is unspecified. {required_quotes} written quotes are required for ₹{int(effective_amount):,}.",
                reason="Must verify the exact number of attached written quotes before approval.",
                required_action=f"Confirm at least {required_quotes} written quotes are attached.",
                responsible_person=procurement_head.name if procurement_head else "Procurement",
            ))
        else:
            is_on_hold = True
            checks.append(PolicyCheckResult(
                policy_id="P02", policy_code="P-02", policy_name=p_name("P02", "Quotes"),
                result="Failed",
                evidence=f"Only {actual_quotes if actual_quotes is not None else 0} written quote(s) provided; {required_quotes} required for ₹{int(effective_amount):,}.",
                reason=f"Purchases above ₹{'2,00,000' if required_quotes == 3 else '50,000'} require at least {required_quotes} written quotes under P-02.",
                required_action=f"Hold request and assign Procurement to collect {required_quotes - (actual_quotes or 0)} additional written quote(s), or record a Procurement Head-approved single-source reason.",
                responsible_person=procurement_head.name if procurement_head else "Procurement",
            ))

    # --- P-04: Budget ---
    if req.total_amount_inr is None:
        checks.append(PolicyCheckResult(
            policy_id="P04", policy_code="P-04", policy_name=p_name("P04", "Budget"),
            result="Requires Clarification",
            evidence="Total purchase amount missing.",
            reason="Cannot validate against departmental remaining budget without an amount.",
            required_action="Provide estimated total amount in INR.",
            responsible_person=requester.name if requester else "Requester",
        ))
    elif not budget:
        checks.append(PolicyCheckResult(
            policy_id="P04", policy_code="P-04", policy_name=p_name("P04", "Budget"),
            result="Requires Clarification",
            evidence=f"No 2026Q4 budget record found for department '{dept_name}'.",
            reason="Budget check requires an allocated department budget.",
            required_action="Confirm requester's budget-holding department with Finance.",
            responsible_person=finance_head.name if finance_head else "Finance Head",
        ))
    elif req.total_amount_inr > budget.remaining_inr:
        needs_budget_exception = True
        shortfall = req.total_amount_inr - budget.remaining_inr
        checks.append(PolicyCheckResult(
            policy_id="P04", policy_code="P-04", policy_name=p_name("P04", "Budget"),
            result="Requires Human Approval",
            evidence=(
                f"{dept_name} remaining budget (2026Q4): ₹{int(budget.remaining_inr):,} "
                f"(allocated ₹{int(budget.allocated_inr):,}, spent ₹{int(budget.spent_inr):,}). "
                f"Request amount: ₹{int(req.total_amount_inr):,} — shortfall of ₹{int(shortfall):,}."
            ),
            reason="Purchase exceeds requesting department's remaining budget. Requires a written exception from the Finance Head.",
            required_action="Obtain written Finance Head budget exception before releasing PO.",
            responsible_person=finance_head.name if finance_head else "Finance Head",
        ))
    else:
        checks.append(PolicyCheckResult(
            policy_id="P04", policy_code="P-04", policy_name=p_name("P04", "Budget"),
            result="Passed",
            evidence=(
                f"{dept_name} remaining budget (2026Q4): ₹{int(budget.remaining_inr):,}. "
                f"Request amount: ₹{int(req.total_amount_inr):,} fits within remaining budget."
            ),
            reason="Sufficient departmental budget available.",
            required_action="None.",
            responsible_person="Finance",
        ))

    # --- P-06: SLA & Escalation ---
    is_urgent = (req.urgency == "urgent")
    is_urgent_valid = bool(is_urgent and req.urgency_reason and req.urgency_reason.strip())
    sla_days = 1 if is_urgent_valid else 2
    if is_urgent_valid:
        checks.append(PolicyCheckResult(
            policy_id="P06", policy_code="P-06", policy_name=p_name("P06", "Response times and escalation"),
            result="Passed",
            evidence=f"Marked urgent with valid reason: '{req.urgency_reason}'.",
            reason="Urgent requests with a valid reason receive 1 working day per approval step.",
            required_action="Set SLA deadline to 1 working day per step; notify requester at every stage change.",
            responsible_person="System",
        ))
    elif is_urgent and not is_urgent_valid:
        checks.append(PolicyCheckResult(
            policy_id="P06", policy_code="P-06", policy_name=p_name("P06", "Response times and escalation"),
            result="Requires Clarification",
            evidence="Request marked urgent, but no valid operational reason was provided.",
            reason="P-06 grants 1-working-day SLA only when urgent WITH a reason; otherwise standard 2 working days apply.",
            required_action="Apply standard 2-working-day SLA unless requester provides a valid urgency justification.",
            responsible_person=requester.name if requester else "Requester",
        ))
    else:
        checks.append(PolicyCheckResult(
            policy_id="P06", policy_code="P-06", policy_name=p_name("P06", "Response times and escalation"),
            result="Passed",
            evidence="Standard priority request.",
            reason="Each approval step gets 2 working days; reminder on day 2, escalation to approver's manager on day 3.",
            required_action="Track working-day SLA and notify requester at every stage change.",
            responsible_person="System",
        ))

    # --- P-01, P-07, P-08: Approval Matrix, Leave/Delegation, Separation of Duties ---
    delegation_notes: List[str] = []
    sod_notes: List[str] = []

    if effective_amount is None:
        is_clarification_needed = True
        checks.append(PolicyCheckResult(
            policy_id="P01", policy_code="P-01", policy_name=p_name("P01", "Approval matrix (purchases)"),
            result="Requires Clarification",
            evidence="Amount missing; cannot determine approval tier.",
            reason="Approval hierarchy depends on total amount including tax.",
            required_action="Provide total estimated amount in INR.",
            responsible_person=requester.name if requester else "Requester",
        ))
        checks.append(PolicyCheckResult(
            policy_id="P07", policy_code="P-07", policy_name=p_name("P07", "Leave and delegation"),
            result="Pending",
            evidence="Awaiting approval hierarchy resolution.",
            reason="Leave and delegation checks run once approvers are determined.",
            required_action="None until amount is provided.",
            responsible_person="System",
        ))
        checks.append(PolicyCheckResult(
            policy_id="P08", policy_code="P-08", policy_name=p_name("P08", "Separation of duties"),
            result="Pending",
            evidence="Awaiting approval hierarchy resolution.",
            reason="SOD check requires resolved approver identities.",
            required_action="None until amount is provided.",
            responsible_person="System",
        ))
    else:
        # Build sequential chain according to P-01
        raw_chain: List[Tuple[str, Optional[User], str]] = []
        if effective_amount <= 25000:
            raw_chain.append(("line_manager", line_manager, f"Amount ₹{int(effective_amount):,} ≤ ₹25,000 requires Line Manager approval (P-01)."))
            tier_label = "Line Manager"
        elif effective_amount <= 100000:
            raw_chain.append(("dept_head", dept_head, f"Amount ₹{int(effective_amount):,} (> ₹25,000 and ≤ ₹1,00,000) requires Department Head approval (P-01)."))
            tier_label = "Department Head"
        elif effective_amount <= 500000:
            raw_chain.append(("dept_head", dept_head, f"Amount ₹{int(effective_amount):,} (> ₹1,00,000 and ≤ ₹5,00,000) requires Department Head approval (P-01)."))
            raw_chain.append(("finance_head", finance_head, f"Sequential Finance Head approval required after Department Head for ₹{int(effective_amount):,} (P-01)."))
            tier_label = "Department Head → Finance Head"
        else:
            raw_chain.append(("dept_head", dept_head, f"Amount ₹{int(effective_amount):,} (> ₹5,00,000) requires Department Head approval (P-01)."))
            raw_chain.append(("finance_head", finance_head, f"Sequential Finance Head approval required for ₹{int(effective_amount):,} (P-01)."))
            raw_chain.append(("director", director, f"Sequential Director approval required after Finance Head for ₹{int(effective_amount):,} (P-01)."))
            tier_label = "Department Head → Finance Head → Director"

        # Sequential approval chain:
        #   1. Finance Head written budget exception FIRST (P-04) — nobody should approve an over-budget purchase without a cleared exception
        #   2. IT Security Review (P-03) if storing employee/customer data
        #   3. Single-source Procurement Head approval (P-02) if applicable
        #   4. Sequential P-01 approval matrix (line_manager / dept_head -> finance_head -> director)
        seq = 1
        if not is_rejected and needs_budget_exception:
            f_assigned, f_del, f_esc, f_notes = resolve_approver_with_leave_and_sod(
                original=finance_head, requester=requester, check_date=check_date,
                users_by_id=users_by_id, director=director,
            )
            for n in f_notes:
                (delegation_notes if n.startswith("P-07") else sod_notes).append(n)
            approvals.append(ApprovalAssignment(
                sequence_order=seq, approval_type="budget_exception",
                original_approver_id=finance_head.id if finance_head else None,
                assigned_approver_id=f_assigned.id if f_assigned else None,
                delegated_from_id=f_del, escalated_from_id=f_esc,
                policy_ref="P-04, P-09",
                reason_required=f"Written budget exception required from Finance Head BEFORE purchase approvals (request ₹{int(req.total_amount_inr):,} exceeds {dept_name} remaining budget ₹{int(budget.remaining_inr):,}).",
                escalation_note=" ".join(f_notes) if f_notes else None,
            ))
            seq += 1

        if not is_rejected and needs_it_security_review:
            it_assigned, it_del, it_esc, it_notes = resolve_approver_with_leave_and_sod(
                original=it_head, requester=requester, check_date=check_date,
                users_by_id=users_by_id, director=director,
            )
            for n in it_notes:
                (delegation_notes if n.startswith("P-07") else sod_notes).append(n)
            approvals.append(ApprovalAssignment(
                sequence_order=seq, approval_type="it_security",
                original_approver_id=it_head.id if it_head else None,
                assigned_approver_id=it_assigned.id if it_assigned else None,
                delegated_from_id=it_del, escalated_from_id=it_esc,
                policy_ref="P-03, P-09",
                reason_required="IT security review required for software storing employee or customer data.",
                escalation_note=" ".join(it_notes) if it_notes else None,
            ))
            seq += 1

        # Add single-source Procurement Head approval if already queued
        for a in list(approvals):
            if a.sequence_order == 0:
                a.sequence_order = seq
                seq += 1

        # If not rejected, resolve each sequential approver with P-07 + P-08
        if not is_rejected:
            for a_type, orig, reason_txt in raw_chain:
                assigned, del_from, esc_from, notes = resolve_approver_with_leave_and_sod(
                    original=orig, requester=requester, check_date=check_date,
                    users_by_id=users_by_id, director=director,
                )
                for n in notes:
                    (delegation_notes if n.startswith("P-07") else sod_notes).append(n)
                approvals.append(ApprovalAssignment(
                    sequence_order=seq, approval_type=a_type,
                    original_approver_id=orig.id if orig else None,
                    assigned_approver_id=assigned.id if assigned else None,
                    delegated_from_id=del_from, escalated_from_id=esc_from,
                    policy_ref="P-01" + (", P-09" if effective_amount > 25000 else ""),
                    reason_required=reason_txt + (" " + " ".join(notes) if notes else ""),
                    escalation_note=" ".join(notes) if notes else None,
                ))
                seq += 1

        # Ensure approvals are strictly ordered by sequence_order
        approvals.sort(key=lambda a: a.sequence_order)

        split_note = f" (using P-05 aggregated total ₹{int(split_total):,})" if split_total is not None else ""
        checks.append(PolicyCheckResult(
            policy_id="P01", policy_code="P-01", policy_name=p_name("P01", "Approval matrix (purchases)"),
            result="Not Applicable" if is_rejected else "Requires Human Approval",
            evidence=f"Effective amount: ₹{int(effective_amount):,}{split_note}. Required tier: {tier_label}.",
            reason="Sequential approvals required before PO release." if not is_rejected else "Request already rejected by P-03.",
            required_action="Complete approvals in exact sequence before releasing PO." if not is_rejected else "None (rejected).",
            responsible_person=tier_label if not is_rejected else "None",
        ))

        if delegation_notes:
            checks.append(PolicyCheckResult(
                policy_id="P07", policy_code="P-07", policy_name=p_name("P07", "Leave and delegation"),
                result="Requires Human Approval",
                evidence=f"Checked employee leave windows on request date {check_date.isoformat()}. " + " | ".join(delegation_notes),
                reason="Approvers on leave must delegate to registered delegate (or escalate to manager if no delegate / delegate is requester).",
                required_action="Route approval to resolved delegate or escalated manager.",
                responsible_person="Resolved Delegate / Manager",
            ))
        else:
            checks.append(PolicyCheckResult(
                policy_id="P07", policy_code="P-07", policy_name=p_name("P07", "Leave and delegation"),
                result="Passed",
                evidence=f"All assigned approvers are active (not on leave) on request date {check_date.isoformat()}.",
                reason="No delegation or leave escalation required.",
                required_action="None.",
                responsible_person="System",
            ))

        if sod_notes:
            checks.append(PolicyCheckResult(
                policy_id="P08", policy_code="P-08", policy_name=p_name("P08", "Separation of duties"),
                result="Requires Human Approval",
                evidence=" | ".join(sod_notes),
                reason="Nobody may approve their own request, and purchase approvers may never release or pay the PO.",
                required_action="Maintain rerouted approver chain and enforce PO releaser ≠ purchase approver.",
                responsible_person="Escalated Manager / Procurement Officer",
            ))
        else:
            checks.append(PolicyCheckResult(
                policy_id="P08", policy_code="P-08", policy_name=p_name("P08", "Separation of duties"),
                result="Passed",
                evidence="Requester is distinct from all assigned approvers; PO release locked to non-approver.",
                reason="Separation of duties satisfied.",
                required_action="Enforce releaser ≠ approver at PO release time.",
                responsible_person="System",
            ))

    # --- P-09: Human Authorisation ---
    if is_rejected:
        checks.append(PolicyCheckResult(
            policy_id="P09", policy_code="P-09", policy_name=p_name("P09", "Human authorisation"),
            result="Not Applicable",
            evidence="Request rejected due to policy violation (P-03).",
            reason="No PO release or approval will occur.",
            required_action="None.",
            responsible_person="None",
        ))
    elif (effective_amount is not None and effective_amount > 25000) or needs_budget_exception or needs_it_security_review:
        checks.append(PolicyCheckResult(
            policy_id="P09", policy_code="P-09", policy_name=p_name("P09", "Human authorisation"),
            result="Requires Human Approval",
            evidence=f"Covers approval above ₹25,000, PO release, and/or budget exception ({'yes' if needs_budget_exception else 'no'}).",
            reason="Named human confirmation is mandatory; software may prepare, route, remind and record only.",
            required_action="Obtain explicit named human sign-off on all approval steps and PO release.",
            responsible_person="Named Approvers & PO Releaser",
        ))
    else:
        checks.append(PolicyCheckResult(
            policy_id="P09", policy_code="P-09", policy_name=p_name("P09", "Human authorisation"),
            result="Requires Human Approval",
            evidence="PO release requires named human confirmation even for purchases ≤ ₹25,000.",
            reason="P-09 prohibits autonomous software PO release.",
            required_action="Named human approver + distinct PO releaser required.",
            responsible_person="Line Manager & Procurement",
        ))

    # --- P-10: Records ---
    checks.append(PolicyCheckResult(
        policy_id="P10", policy_code="P-10", policy_name=p_name("P10", "Records"),
        result="Passed",
        evidence="All 10 policy checks evaluated with evidence, reason, actor, policy reference, and timestamp.",
        reason="Every decision must record who, when, which policy, and reason in append-only audit history.",
        required_action="Persist audit events on every subsequent state transition.",
        responsible_person="WORKLINE Audit Engine",
    ))

    _save_checks(db, req.id, checks)

    wf_type = "software_subscription" if req.category == "software_subscription" else "procurement"
    return PolicyEvaluationBundle(
        checks=checks,
        approvals=approvals,
        workflow_type=wf_type,
        is_rejected=is_rejected,
        is_clarification_needed=is_clarification_needed,
        is_on_hold=is_on_hold,
        rejection_reason=rejection_reason,
        split_request_ids=split_ids,
        split_group_amount_inr=split_total,
        effective_amount_inr=effective_amount,
        sla_days_per_step=sla_days,
        is_urgent_valid=is_urgent_valid,
        needs_it_security_review=needs_it_security_review,
        needs_budget_exception=needs_budget_exception,
        notify_procurement_blacklist=notify_procurement_blacklist,
    )


def _save_checks(db: Session, request_id: str, checks: List[PolicyCheckResult]) -> None:
    db.query(PolicyEvaluation).filter(PolicyEvaluation.request_id == request_id).delete()
    for c in checks:
        db.add(PolicyEvaluation(
            request_id=request_id,
            policy_id=c.policy_id,
            policy_code=c.policy_code,
            policy_name=c.policy_name,
            result=c.result,
            evidence=c.evidence,
            reason=c.reason,
            required_action=c.required_action,
            responsible_person=c.responsible_person,
            timestamp=c.timestamp,
        ))
    db.flush()
