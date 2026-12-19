from datetime import datetime, date, timedelta
from typing import Optional


def is_working_day(d: date) -> bool:
    """Standard Monday-Friday working-day calendar."""
    return d.weekday() < 5


def add_working_days(start: datetime, days: int) -> datetime:
    """Add N working days (Mon-Fri) preserving time of day."""
    if days <= 0:
        return start
    current = start
    added = 0
    while added < days:
        current = current + timedelta(days=1)
        if is_working_day(current.date()):
            added += 1
    return current


def working_days_between(start: date, end: date) -> int:
    """Count working days elapsed between start (exclusive) and end (inclusive)."""
    if end <= start:
        return 0
    count = 0
    cur = start
    while cur < end:
        cur += timedelta(days=1)
        if is_working_day(cur):
            count += 1
    return count


def parse_iso_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def parse_iso_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def is_date_in_range(check_date: date, start_str: Optional[str], end_str: Optional[str]) -> bool:
    s = parse_iso_date(start_str)
    e = parse_iso_date(end_str)
    if not s or not e:
        return False
    return s <= check_date <= e
