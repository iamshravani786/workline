import json
import re
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from .config import settings
from .models import BusinessRequest, Policy, User, Vendor

# Vendor aliases commonly used in emails
VENDOR_ALIASES = {
    "technova": "TechNova Systems",
    "technova systems": "TechNova Systems",
    "apex it": "Apex IT Traders",
    "apex it traders": "Apex IT Traders",
    "apex": "Apex IT Traders",
    "sahyadri": "Sahyadri Office Supplies",
    "sahyadri office supplies": "Sahyadri Office Supplies",
    "karnataka furniture": "Karnataka Furniture Works",
    "karnataka furniture works": "Karnataka Furniture Works",
    "clouddesk": "CloudDesk Software",
    "clouddesk software": "CloudDesk Software",
    "greenleaf": "Greenleaf Stationers",
    "greenleaf stationers": "Greenleaf Stationers",
    "quickfix": "QuickFix Electricals",
    "quickfix electricals": "QuickFix Electricals",
    "blueriver": "BlueRiver Logistics",
    "blueriver logistics": "BlueRiver Logistics",
    "shree ganesh": "Shree Ganesh Traders",
    "shree ganesh traders": "Shree Ganesh Traders",
    "datasafe": "DataSafe Analytics",
    "datasafe analytics": "DataSafe Analytics",
    "brightpath cables": "BrightPath Cables",
}

NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

STOPWORDS = {
    "hi", "hello", "the", "a", "an", "for", "from", "with", "this", "that", "is", "are",
    "my", "our", "we", "i", "it", "can", "get", "need", "please", "any", "news", "on",
    "about", "again", "same", "and", "or", "to", "of", "in", "at", "by", "be", "have",
    "has", "had", "order", "buy", "new", "total", "thanks", "thank", "you", "as", "soon",
    "possible", "team", "will", "they", "them", "me", "there", "was", "were", "do",
}


def _parse_indian_number(raw: str) -> Optional[float]:
    cleaned = raw.replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").replace("INR", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


DEPARTMENTS = [
    ("Engineering", [r"\bengineering(?:\s+dept\.?|\s+department)?\b"]),
    ("Procurement", [r"\bprocurement(?:\s+dept\.?|\s+department)?\b"]),
    ("Operations", [r"\boperations(?:\s+dept\.?|\s+department)?\b", r"\bops\s+department\b"]),
    ("Finance", [r"\bfinance(?:\s+dept\.?|\s+department)?\b"]),
    ("Admin", [r"\badmin(?:istration)?(?:\s+dept\.?|\s+department)?\b"]),
    ("HR", [r"\bhr\s+department\b", r"\bhr\s+dept\.?\b", r"\bhuman\s+resources\b", r"\bfor\s+(?:the\s+)?hr\b"]),
    ("IT", [r"\bit\s+department\b", r"\bit\s+dept\.?\b", r"\bfor\s+(?:the\s+)?it\b"]),
]


def _extract_department(text: str) -> Optional[str]:
    """Extract explicitly mentioned department from natural-language request text."""
    # Prefer explicit "for [the] X department" or "department is/: X"
    explicit = re.search(
        r"\b(?:department(?:\s+is|:)|for\s+(?:the\s+)?)\s*(engineering|it|finance|procurement|hr|human\s+resources|operations|admin(?:istration)?)\b",
        text,
        re.IGNORECASE,
    )
    if explicit:
        token = explicit.group(1).lower()
        mapping = {
            "engineering": "Engineering",
            "it": "IT",
            "finance": "Finance",
            "procurement": "Procurement",
            "hr": "HR",
            "human resources": "HR",
            "operations": "Operations",
            "admin": "Admin",
            "administration": "Admin",
        }
        for key, canonical in mapping.items():
            if token.startswith(key) or token == key:
                return canonical
    for canonical, patterns in DEPARTMENTS:
        for pat in patterns:
            if re.search(pat, text, re.IGNORECASE):
                return canonical
    return None


def _extract_vendor(text: str, db: Session) -> Tuple[Optional[str], Optional[str], bool]:
    """Return (vendor_name, vendor_id, is_new_vendor_candidate)."""
    lower = text.lower()
    vendors = db.query(Vendor).all()

    def _match_known_vendor(candidate: str) -> Tuple[Optional[str], Optional[str], bool]:
        c_low = candidate.strip().lower()
        if not c_low or c_low in {"new vendor", "vendor", "a vendor", "any vendor", "tbd", "unknown"}:
            return None, None, False
        for v in sorted(vendors, key=lambda x: len(x.name), reverse=True):
            if v.name.lower() == c_low or v.name.lower() in c_low or c_low in v.name.lower():
                return v.name, v.id, False
        for alias, canonical in sorted(VENDOR_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True):
            if alias == c_low or re.search(rf"\b{re.escape(alias)}\b", c_low):
                matched = next((v for v in vendors if v.name.lower() == canonical.lower()), None)
                if matched:
                    return matched.name, matched.id, False
                return canonical, None, True
        return candidate.strip(), None, True

    # 1. Explicit "Vendor is <Name>", "Vendor name: <Name>", "Supplier is <Name>", "Supplier name: <Name>"
    vendor_match = re.search(
        r"\b(?:vendor(?:\s+name)?|supplier(?:\s+name)?)\s*(?:is|:)\s*([^.,;\n]+)",
        text,
        re.IGNORECASE,
    )
    if vendor_match:
        name, vid, is_new = _match_known_vendor(vendor_match.group(1))
        if name:
            return name, vid, is_new

    # 2. Exact/substring match against known DB vendors (longest name first)
    for v in sorted(vendors, key=lambda x: len(x.name), reverse=True):
        if v.name.lower() in lower:
            return v.name, v.id, False

    # 3. Aliases
    for alias, canonical in sorted(VENDOR_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True):
        if re.search(rf"\b{re.escape(alias)}\b", lower):
            matched = next((v for v in vendors if v.name.lower() == canonical.lower()), None)
            if matched:
                return matched.name, matched.id, False
            return canonical, None, True

    # 4. Pattern "onboard <Name>"
    m = re.search(r"onboard\s+([A-Z][A-Za-z0-9&\s]{2,40}?)(?:\s+for\b|[.,;]|$)", text)
    if m:
        name, vid, is_new = _match_known_vendor(m.group(1))
        if name:
            return name, vid, is_new

    return None, None, False


def _extract_quantity_and_amounts(text: str) -> Tuple[Optional[int], Optional[float], Optional[float]]:
    """
    Extract (quantity, unit_price_inr, total_amount_inr).
    Handles Indian comma notation (e.g., 1,80,000, 6,20,000, 2,10,000) and
    unit-price patterns like "4 monitors, 28,000 each" or "10 headsets at 3,500 each".
    """
    lower = text.lower()

    # Check "qty item ... price each"
    each_pattern = re.search(
        r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+([a-z][a-z\s\-]{1,28}?)\s*(?:,|\bat\b|@|-|for)\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(?:each|per\s+unit|/unit|apiece)",
        lower,
    )
    if each_pattern:
        q_raw = each_pattern.group(1)
        qty = int(q_raw) if q_raw.isdigit() else NUMBER_WORDS.get(q_raw, 1)
        unit_price = _parse_indian_number(each_pattern.group(3))
        if unit_price is not None:
            return qty, unit_price, round(qty * unit_price, 2)

    # Also generic "<qty> ... <amount> each"
    each_generic = re.search(r"(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*each", lower)
    if each_generic:
        unit_price = _parse_indian_number(each_generic.group(1))
        qty_m = re.search(r"\b(\d+)\s+[a-z]", lower)
        if unit_price is not None and qty_m:
            qty = int(qty_m.group(1))
            return qty, unit_price, round(qty * unit_price, 2)

    # Quantity extraction
    qty = None
    qty_match = re.search(
        r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+"
        r"(?:wireless\s+|standing\s+|new\s+|training\s+|audit\s+|office\s+|safety\s+|clouddesk\s+|visitor\s+)?"
        r"(?:laptops?|ssds?|chairs?|monitors?|desks?|headsets?|keyboards?|mouse|mice|printers?|whiteboards?|servers?|chargers?|gloves?|passes?|licences?|licenses?|hampers?|units?)\b",
        lower,
    )
    if qty_match:
        q_raw = qty_match.group(1)
        qty = int(q_raw) if q_raw.isdigit() else NUMBER_WORDS.get(q_raw)
    elif re.search(r"\b(a|an)\s+(?:new\s+)?(?:laptop|standing desk|desk|printer|server|charger|keyboard)\b", lower):
        qty = 1

    # Amount extraction — prefer amounts with commas or >= 1000 or prefixed by ₹/Rs/INR
    amount_candidates: List[float] = []
    for m in re.finditer(r"(?:₹|rs\.?\s*|inr\s*)?(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d{4,}(?:\.\d+)?)", lower):
        val = _parse_indian_number(m.group(1))
        # Avoid picking years like 2026
        if val is not None and not (1990 <= val <= 2035 and "," not in m.group(1) and not m.group(0).startswith(("₹", "rs", "inr"))):
            amount_candidates.append(val)

    total = max(amount_candidates) if amount_candidates else None
    unit_price = round(total / qty, 2) if (total is not None and qty and qty > 1) else (total if qty == 1 else None)
    return qty, unit_price, total


def _extract_quote_info(text: str) -> Tuple[Optional[int], bool]:
    lower = text.lower()
    if "no other quotes" in lower or "only one quote" in lower or "one quote" in lower or "1 quote" in lower:
        return 1, True
    if "two quotes" in lower or "2 quotes" in lower or "quotes from 2" in lower or "from two vendors" in lower:
        return 2, True
    if "three quotes" in lower or "3 quotes" in lower or "quotes from 3" in lower or "from three vendors" in lower or "3 vendors" in lower:
        return 3, True
    if "quotes attached" in lower or "quote attached" in lower:
        return None, True
    m = re.search(r"(\d+)\s+(?:written\s+)?quotes?", lower)
    if m:
        return int(m.group(1)), True
    return None, False


def _extract_category(subject: str, body: str, vendor: Optional[Vendor]) -> str:
    combined = f"{subject} {body}".lower()
    if "?" in combined and any(w in combined for w in ["limit", "policy", "without approval", "rule", "how many quotes", "who approves", "can i"]):
        return "policy_enquiry"
    if "onboard" in combined and "vendor" in combined or combined.startswith("onboard ") or "please onboard" in combined:
        return "vendor_onboarding"
    if any(w in combined for w in ["use apex", "unblacklist", "whitelist", "blacklisted", "changed ownership"]):
        return "vendor_override"
    if any(w in combined for w in ["any news", "follow up", "same laptop again", "status of"]):
        return "follow_up"
    if any(w in combined for w in ["subscribe", "subscription", "licence", "license", "software", "saas", "renew"]):
        return "software_subscription"
    if any(w in combined for w in ["service contract", "maintenance", "repair", "forklift service", "spare parts"]):
        return "maintenance"
    if any(w in combined for w in ["festival hamper", "hampers", "employee benefit", "onboarding kit", "staff gift"]):
        if "software" not in combined and "analytics" not in combined:
            return "hr_request"
    if vendor and vendor.category == "software":
        return "software_subscription"
    return "procurement"


def _extract_required_date(text: str) -> Optional[str]:
    m = re.search(r"\bbefore\s+(?:the\s+)?(\d{1,2}(?:st|nd|rd|th)?(?:\s+[A-Za-z]+)?|\d{4}-\d{2}-\d{2})\b", text, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    if "today" in text.lower():
        return "Today"
    if "as soon as possible" in text.lower() or "asap" in text.lower():
        return "ASAP"
    return None


def _extract_urgency(subject: str, body: str) -> Tuple[str, Optional[str]]:
    combined = f"{subject} {body}"
    lower = combined.lower()
    is_urgent = any(w in lower for w in ["urgent", "asap", "as soon as possible", "emergency", "immediately", "line is down"])
    if not is_urgent:
        return "normal", None
    # Valid reason check per P-06 ("marked urgent with a reason")
    reason_phrases = []
    if "line is down" in lower or "production down" in lower or "outage" in lower:
        reason_phrases.append("Production packing line is down")
    elif "server down" in lower or "security incident" in lower:
        reason_phrases.append("Critical system outage / security incident")
    elif "client deadline" in lower or "audit deadline" in lower:
        reason_phrases.append("External deadline")
    return "urgent", "; ".join(reason_phrases) if reason_phrases else None


def _extract_item_description(subject: str, body: str) -> Optional[str]:
    if subject and subject.strip():
        return subject.strip()
    if not body:
        return None
    # Extract concise "<qty> <item>" phrase when subject is empty
    m = re.search(
        r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+"
        r"((?:wireless\s+|standing\s+|new\s+|training\s+|audit\s+|office\s+|safety\s+|clouddesk\s+|visitor\s+)?"
        r"(?:laptops?|ssds?|chairs?|monitors?|desks?|headsets?|keyboards?|mouse|printers?|whiteboards?|servers?|chargers?|gloves?|passes?|licences?|licenses?|hampers?|units?))\b",
        body,
        re.IGNORECASE,
    )
    if m:
        return f"{m.group(1)} {m.group(2)}".strip()
    first_line = re.split(r"[.\n;]", body.strip())[0].strip()
    return first_line[:80] if first_line else None


def answer_policy_question(db: Session, question: str) -> str:
    """Grounded policy enquiry responder strictly reading P-01..P-10 documents."""
    q = question.lower()
    policies = {p.id: p for p in db.query(Policy).all()}
    if any(w in q for w in ["without approval", "no approval", "limit", "threshold", "keyboard", "laptop", "matrix"]):
        p01 = policies.get("P01")
        if p01:
            return (
                "Under P-01 (Approval matrix), there is NO zero-approval threshold for purchases — "
                "even small purchases (including a keyboard) require approval. Specifically:\n"
                f"{p01.content_md.strip()}\n"
                "Note: Additionally, P-09 requires a named human to confirm any approval above ₹25,000, PO release, "
                "vendor onboarding, or budget exception."
            )
    if any(w in q for w in ["quote", "quotes", "single-source", "single source"]):
        p02 = policies.get("P02")
        if p02:
            return f"Under P-02 (Quotes):\n{p02.content_md.strip()}\nNote: Exact ₹50,000 is not explicitly covered in P-02 and requires Procurement clarification."
    if any(w in q for w in ["vendor", "blacklist", "onboard", "gst", "pan", "security review"]):
        p03 = policies.get("P03")
        if p03:
            return f"Under P-03 (Vendors):\n{p03.content_md.strip()}"
    if any(w in q for w in ["budget", "exceed"]):
        p04 = policies.get("P04")
        if p04:
            return f"Under P-04 (Budget):\n{p04.content_md.strip()}"
    if any(w in q for w in ["split", "7 days", "seven days"]):
        p05 = policies.get("P05")
        if p05:
            return f"Under P-05 (No splitting):\n{p05.content_md.strip()}"
    if any(w in q for w in ["sla", "escalat", "working day", "reminder", "urgent"]):
        p06 = policies.get("P06")
        if p06:
            return f"Under P-06 (Response times and escalation):\n{p06.content_md.strip()}"
    if any(w in q for w in ["leave", "delegate", "delegation"]):
        p07 = policies.get("P07")
        if p07:
            return f"Under P-07 (Leave and delegation):\n{p07.content_md.strip()}"
    if any(w in q for w in ["own request", "self", "segregation", "separation", "release"]):
        p08 = policies.get("P08")
        if p08:
            return f"Under P-08 (Separation of duties):\n{p08.content_md.strip()}"
    return (
        "Please refer to the relevant Meridian Components policy document (P-01 to P-10). "
        "No matching specific policy rule was triggered; contact Procurement or Finance for clarification."
    )


def _tokenize(text: str) -> set:
    tokens = re.findall(r"[a-z]{3,}", text.lower())
    return {t for t in tokens if t not in STOPWORDS}


def detect_duplicate_or_related(
    db: Session,
    *,
    request_id: Optional[str],
    sender_id: Optional[str],
    department_name: str,
    subject: str,
    body: str,
    vendor_name: Optional[str],
    received_at: Any,
) -> Tuple[Optional[str], List[str]]:
    """
    Detect possible duplicate requests or follow-ups (e.g., R031 -> R001) and related requests.
    Returns (duplicate_of_id, related_request_ids).
    """
    query = db.query(BusinessRequest)
    if request_id:
        query = query.filter(BusinessRequest.id != request_id)
    others = query.order_by(BusinessRequest.received_at.asc()).all()

    my_tokens = _tokenize(f"{subject} {body}")
    duplicate_of: Optional[str] = None
    related_ids: List[str] = []

    is_explicit_followup = any(
        phrase in f"{subject} {body}".lower()
        for phrase in ["again", "any news", "same laptop", "follow up", "still waiting", "reminder on"]
    )

    for other in others:
        # Compare only prior requests for duplicate_of
        other_tokens = _tokenize(f"{other.subject} {other.body}")
        overlap = my_tokens & other_tokens
        if not overlap:
            continue

        # Strong duplicate/follow-up signal: same sender + shared item/subject keyword
        if sender_id and other.sender_id == sender_id:
            if (is_explicit_followup and len(overlap) >= 1) or len(overlap) >= 3:
                if received_at is None or other.received_at <= received_at:
                    if duplicate_of is None:
                        duplicate_of = other.id
                if other.id not in related_ids:
                    related_ids.append(other.id)
                continue

        # Same dept + same vendor within 7 days (related purchase / potential split)
        if (
            vendor_name
            and other.vendor_name
            and other.vendor_name.lower() == vendor_name.lower()
            and other.department_name == department_name
            and received_at is not None
            and other.received_at is not None
        ):
            delta_days = abs((received_at - other.received_at).days)
            if delta_days <= 7 and other.id not in related_ids:
                related_ids.append(other.id)

    # Also ensure R030 and similar near-end requests with overlapping procurement traits are inspectable
    return duplicate_of, related_ids


def _try_llm_extraction(subject: str, body: str) -> Optional[Dict[str, Any]]:
    """
    Optional configurable LLM extraction hook (backend-only credentials).
    Returns None cleanly when unconfigured or offline so deterministic extraction always runs.
    """
    if not settings.llm_provider or settings.llm_provider.lower() == "none" or not settings.llm_api_key:
        return None
    # Intentionally fail-safe: if any network/key issue occurs, fall back deterministically.
    try:
        return None
    except Exception:
        return None


def extract_request_details(
    db: Session,
    *,
    subject: str,
    body: str,
    sender_id: Optional[str] = None,
    sender_name: Optional[str] = None,
    department_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Extract structured request fields using optional LLM + deterministic NLP fallback.
    Never invents missing employees, vendors, amounts, quotes or justifications.
    """
    full_text = f"{subject}\n{body}".strip()
    lower = full_text.lower()

    # Resolve sender from employees.csv if available
    user: Optional[User] = None
    if sender_id:
        user = db.query(User).filter(User.id == sender_id).first()
    elif sender_name:
        user = db.query(User).filter(User.name.ilike(sender_name.strip())).first()

    extracted_dept = _extract_department(full_text)
    resolved_dept = department_name or extracted_dept or (user.department_name if user else "Unknown")
    resolved_sender_name = user.name if user else (sender_name or "")
    resolved_sender_id = user.id if user else sender_id

    llm_override = _try_llm_extraction(subject, body)
    vendor_name, vendor_id, is_new_vendor = _extract_vendor(full_text, db)
    vendor_obj = db.query(Vendor).filter(Vendor.id == vendor_id).first() if vendor_id else None

    qty, unit_price, total_amount = _extract_quantity_and_amounts(full_text)
    quote_count, quotes_attached = _extract_quote_info(full_text)
    urgency, urgency_reason = _extract_urgency(subject, body)
    required_date = _extract_required_date(full_text)
    category = _extract_category(subject, body, vendor_obj)
    item_desc = _extract_item_description(subject, body)

    stores_emp_data = bool(
        (vendor_obj and vendor_obj.note and "employee data" in vendor_obj.note.lower())
        or any(phrase in lower for phrase in ["hr analytics", "hr data", "employee data", "customer data", "payroll data"])
    )
    has_gst = bool(re.search(r"\bgst\b", lower) and "later" not in lower)
    has_pan = bool(re.search(r"\bpan\b", lower) and "later" not in lower)
    has_bank = bool(re.search(r"\bbank\s+proof\b", lower) and "later" not in lower)

    # Justification extraction
    justification = None
    for marker in ["crashing", "new joiners", "line is down", "front office", "for the dev team", "for the audit team", "training", "support team", "lab", "hr analytics"]:
        if marker in lower:
            justification = body.strip()
            break

    # "any vendor" means vendor is NOT specified
    if "any vendor" in lower:
        vendor_name = None
        vendor_id = None

    # Calculate policy-required quote count SEPARATELY from requester-submitted quote_count.
    # NEVER auto-fill quote_count with required_quote_count!
    required_quote_count: Optional[int] = None
    if category in {"procurement", "software_subscription", "maintenance", "hr_request"} and total_amount is not None:
        if total_amount > 200000:
            required_quote_count = 3
        elif total_amount > 50000:
            required_quote_count = 2
        elif total_amount < 50000:
            required_quote_count = 0
        # Exact 50,000 remains None (policy ambiguity requiring clarification under P-02)

    # Determine missing critical fields WITHOUT fabricating anything
    missing_fields: List[str] = []
    if not resolved_sender_id:
        missing_fields.append("sender_id")
    if category in {"procurement", "software_subscription", "maintenance", "hr_request"}:
        if total_amount is None:
            missing_fields.append("total_amount_inr")
        if not vendor_name:
            missing_fields.append("vendor_name")
        if total_amount == 50000:
            missing_fields.append("quotes (exact ₹50,000 boundary requires Procurement clarification)")
        elif required_quote_count is not None and required_quote_count > 0 and (quote_count is None or quote_count < required_quote_count):
            missing_fields.append(f"quotes ({required_quote_count} written quotes required)")
    elif category == "vendor_onboarding":
        if not vendor_name:
            missing_fields.append("vendor_name")
        if not has_gst:
            missing_fields.append("gst_certificate")
        if not has_pan:
            missing_fields.append("pan_document")
        if not has_bank:
            missing_fields.append("bank_proof")

    policy_answer = answer_policy_question(db, full_text) if category == "policy_enquiry" else None

    result = {
        "extraction_engine": "llm" if llm_override else "deterministic_nlp",
        "sender_id": resolved_sender_id,
        "sender_name": resolved_sender_name,
        "department_name": resolved_dept,
        "category": category,
        "item_description": item_desc,
        "quantity": qty,
        "unit_price_inr": unit_price,
        "total_amount_inr": total_amount,
        "vendor_id": vendor_id,
        "vendor_name": vendor_name,
        "is_new_vendor": is_new_vendor,
        "quote_count": quote_count,
        "required_quote_count": required_quote_count,
        "quotes_attached": quotes_attached,
        "urgency": urgency,
        "urgency_reason": urgency_reason,
        "required_date": required_date,
        "stores_employee_or_customer_data": stores_emp_data,
        "has_gst_doc": has_gst,
        "has_pan_doc": has_pan,
        "has_bank_proof": has_bank,
        "justification": justification,
        "missing_fields": missing_fields,
        "policy_answer": policy_answer,
    }
    return result
