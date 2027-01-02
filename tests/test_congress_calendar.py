"""The date rules that decide which Congress is refreshed and when "nothing published" is still normal."""

from datetime import date

from opendiscourse_research.congress_calendar import (
    FIRST_LAW_DAYS,
    congresses_to_refresh,
    current_congress,
    may_be_unpublished,
)


def test_the_congress_changes_with_the_odd_year() -> None:
    assert [current_congress(d) for d in (date(2026, 12, 31), date(2027, 1, 1), date(2028, 12, 31), date(2029, 1, 3))] == [119, 120, 120, 121]


def test_the_previous_congress_is_kept_for_half_a_year() -> None:
    assert congresses_to_refresh(date(2026, 12, 31)) == (119,)
    assert congresses_to_refresh(date(2027, 1, 2)) == (119, 120)
    assert congresses_to_refresh(date(2027, 7, 1)) == (119, 120)
    assert congresses_to_refresh(date(2027, 7, 2)) == (120,)


def test_nothing_published_is_normal_only_for_a_new_congress_and_only_for_a_while() -> None:
    assert may_be_unpublished(120, day=date(2027, 1, 2)) and may_be_unpublished(120, day=date(2027, 3, 3))
    assert not may_be_unpublished(120, day=date(2027, 3, 4))
    assert may_be_unpublished(120, days=FIRST_LAW_DAYS, day=date(2027, 3, 4))
    assert not may_be_unpublished(119, day=date(2027, 1, 4)) and not may_be_unpublished(121, day=date(2027, 1, 4))
