"""
Branch timezone helpers.

Every branch has its own IANA timezone (default Africa/Nairobi).
A "business day" for a branch is the calendar date in that timezone,
not UTC. This is what session_date is keyed to.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


DEFAULT_TZ = "Africa/Nairobi"


def get_branch_tz(tz_name: str | None) -> ZoneInfo:
    """Return a ZoneInfo, falling back to Africa/Nairobi on bad input."""
    name = (tz_name or "").strip() or DEFAULT_TZ
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return ZoneInfo(DEFAULT_TZ)


def branch_today(tz_name: str | None) -> date:
    """The current calendar date in the branch's timezone."""
    tz = get_branch_tz(tz_name)
    return datetime.now(tz).date()


def branch_now(tz_name: str | None) -> datetime:
    tz = get_branch_tz(tz_name)
    return datetime.now(tz)


def day_bounds_utc(tz_name: str | None, d: date) -> tuple[datetime, datetime]:
    """
    Return [start_utc, end_utc) for the business day d in the branch's
    timezone. Both bounds are timezone-aware datetimes in UTC.
    """
    tz = get_branch_tz(tz_name)
    start_local = datetime.combine(d, time.min, tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)