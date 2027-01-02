"""Which Congress is sitting, and how long a new one may have nothing published (pure date arithmetic)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

# A new Congress has no folder at GovInfo, and no vote menu, until its first bills and votes are published. Within these days that is
# the publisher's normal state; afterwards it is an error again, so a moved folder cannot pass for "nothing yet" for ever.
# The publishers state no limit: these are our own choices. Laws get longer, because a Congress may pass its first one only in spring.
NEW_CONGRESS_DAYS = 60
FIRST_LAW_DAYS = 180
# Laws, bill texts and corrections of a Congress keep arriving after it has ended.
OLD_CONGRESS_DAYS = 180


def today() -> date:
    """Today in UTC, the day every job of this project goes by."""
    return datetime.now(UTC).date()


def first_day(congress: int) -> date:
    """January 3 of the odd year a Congress begins in (since the 74th; earlier ones began in March)."""
    return date(1789 + 2 * (congress - 1), 1, 3)


def current_congress(day: date | None = None) -> int:
    """The Congress of a calendar year. On January 1 and 2 of an odd year that is the one about to begin, which is harmless to ask for."""
    return ((day or today()).year - 1789) // 2 + 1


def may_be_unpublished(congress: int, *, days: int = NEW_CONGRESS_DAYS, day: date | None = None) -> bool:
    """Whether "the publisher has nothing for this Congress" is still normal: only for the newest one, for its first ``days`` days."""
    now = day or today()
    return congress == current_congress(now) and now < first_day(congress) + timedelta(days=days)


def congresses_to_refresh(day: date | None = None) -> tuple[int, ...]:
    """The current Congress, and before it the previous one while its last laws and texts still arrive."""
    now = day or today()
    current = current_congress(now)
    return (current - 1, current) if now < first_day(current) + timedelta(days=OLD_CONGRESS_DAYS) else (current,)
