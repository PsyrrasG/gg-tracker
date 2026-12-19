"""Tests for gg_tracker_stats.fixtures.windows: weekend and midweek, in London time."""

import datetime as dt
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gg_tracker_stats.fixtures.windows import LONDON, Window, WindowKind, window_for

UTC = dt.UTC
WEEKEND, MIDWEEK = WindowKind.WEEKEND, WindowKind.MIDWEEK


def utc(y: int, m: int, d: int, hh: int = 0, mm: int = 0, ss: int = 0, us: int = 0) -> dt.datetime:
    return dt.datetime(y, m, d, hh, mm, ss, us, tzinfo=UTC)


def london(y: int, m: int, d: int, hh: int = 0, mm: int = 0) -> dt.datetime:
    return dt.datetime(y, m, d, hh, mm, tzinfo=LONDON)


# --- Examples -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("now", "kind", "start", "end"),
    [
        # Winter (GMT): boundaries are 00:00Z. Week of Mon 2026-12-14.
        (utc(2026, 12, 14, 12), WEEKEND, utc(2026, 12, 11), utc(2026, 12, 15)),  # Mon
        (utc(2026, 12, 15, 0), MIDWEEK, utc(2026, 12, 15), utc(2026, 12, 18)),  # Tue 00:00
        (utc(2026, 12, 16, 12), MIDWEEK, utc(2026, 12, 15), utc(2026, 12, 18)),  # Wed
        (utc(2026, 12, 17, 23, 59, 59, 999999), MIDWEEK, utc(2026, 12, 15), utc(2026, 12, 18)),
        (utc(2026, 12, 18, 0), WEEKEND, utc(2026, 12, 18), utc(2026, 12, 22)),  # Fri 00:00
        (utc(2026, 12, 19, 15), WEEKEND, utc(2026, 12, 18), utc(2026, 12, 22)),  # Sat
        (utc(2026, 12, 20, 15), WEEKEND, utc(2026, 12, 18), utc(2026, 12, 22)),  # Sun
        (utc(2026, 12, 21, 23, 59, 59, 999999), WEEKEND, utc(2026, 12, 18), utc(2026, 12, 22)),
        # Summer (BST): boundaries are 23:00Z the day before.
        (utc(2027, 6, 14, 22, 30), WEEKEND, utc(2027, 6, 10, 23), utc(2027, 6, 14, 23)),
        (utc(2027, 6, 14, 23, 0), MIDWEEK, utc(2027, 6, 14, 23), utc(2027, 6, 17, 23)),
        (utc(2027, 6, 17, 22, 59), MIDWEEK, utc(2027, 6, 14, 23), utc(2027, 6, 17, 23)),
        (utc(2027, 6, 17, 23, 0), WEEKEND, utc(2027, 6, 17, 23), utc(2027, 6, 21, 23)),
        # Clocks go forward on Sun 2027-03-28: the weekend is an hour short.
        (utc(2027, 3, 27, 15), WEEKEND, utc(2027, 3, 26), utc(2027, 3, 29, 23)),
        (utc(2027, 3, 29, 22, 59), WEEKEND, utc(2027, 3, 26), utc(2027, 3, 29, 23)),
        (utc(2027, 3, 29, 23, 0), MIDWEEK, utc(2027, 3, 29, 23), utc(2027, 4, 1, 23)),
        # Clocks go back on Sun 2027-10-31: the weekend is an hour long.
        (utc(2027, 10, 30, 15), WEEKEND, utc(2027, 10, 28, 23), utc(2027, 11, 2)),
        (utc(2027, 10, 28, 22, 59), MIDWEEK, utc(2027, 10, 25, 23), utc(2027, 10, 28, 23)),
        (utc(2027, 11, 1, 23, 59), WEEKEND, utc(2027, 10, 28, 23), utc(2027, 11, 2)),
    ],
)
def test_window_containing_now(
    now: dt.datetime, kind: WindowKind, start: dt.datetime, end: dt.datetime
) -> None:
    assert window_for(now) == Window(kind, start, end)


def test_mon_2330_bst_is_still_the_weekend() -> None:
    now = london(2027, 6, 14, 23, 30)  # 22:30Z
    window = window_for(now)
    assert window.kind is WEEKEND
    assert now in window
    assert window.end == utc(2027, 6, 14, 23)


def test_the_input_time_zone_does_not_matter() -> None:
    instant = utc(2026, 12, 15, 9)
    madrid = instant.astimezone(ZoneInfo("Europe/Madrid"))
    assert window_for(madrid) == window_for(instant)


def test_window_bounds_are_utc() -> None:
    window = window_for(london(2027, 6, 12, 15))
    assert window.start.tzinfo is UTC
    assert window.end.tzinfo is UTC


@pytest.mark.parametrize(
    ("now", "kind", "start", "end"),
    [
        # Tuesday asking for the weekend: the coming one.
        (utc(2026, 12, 15, 9), WEEKEND, utc(2026, 12, 18), utc(2026, 12, 22)),
        # Saturday asking for midweek: the next one.
        (utc(2026, 12, 19, 9), MIDWEEK, utc(2026, 12, 22), utc(2026, 12, 25)),
        # Asking for the kind we're in: the current one.
        (utc(2026, 12, 19, 9), WEEKEND, utc(2026, 12, 18), utc(2026, 12, 22)),
        (utc(2026, 12, 16, 9), MIDWEEK, utc(2026, 12, 15), utc(2026, 12, 18)),
        # Monday night asking for midweek: starts at midnight.
        (utc(2026, 12, 21, 23, 59), MIDWEEK, utc(2026, 12, 22), utc(2026, 12, 25)),
    ],
)
def test_window_override(
    now: dt.datetime, kind: WindowKind, start: dt.datetime, end: dt.datetime
) -> None:
    assert window_for(now, kind) == Window(kind, start, end)


def test_naive_now_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        window_for(dt.datetime(2026, 12, 19, 12))


def test_contains_rejects_naive_and_ignores_other_types() -> None:
    window = window_for(utc(2026, 12, 19))
    with pytest.raises(ValueError, match="timezone-aware"):
        _ = dt.datetime(2026, 12, 19) in window
    assert "2026-12-19" not in window


# --- Properties -----------------------------------------------------------------------

ZONES = [UTC, LONDON, ZoneInfo("Europe/Madrid"), ZoneInfo("America/New_York")]

instants = st.datetimes(
    min_value=dt.datetime(2020, 1, 1),
    max_value=dt.datetime(2040, 12, 31),
    timezones=st.sampled_from(ZONES),
)
kinds = st.sampled_from(list(WindowKind))


def _other(kind: WindowKind) -> WindowKind:
    return MIDWEEK if kind is WEEKEND else WEEKEND


@given(instants)
def test_every_instant_is_in_exactly_one_window(now: dt.datetime) -> None:
    current = window_for(now)
    containing = [w for w in (window_for(now, k) for k in WindowKind) if now in w]
    assert containing == [current]


@given(instants)
def test_the_window_contains_now(now: dt.datetime) -> None:
    assert now in window_for(now)


@given(instants, kinds)
def test_bounds_are_london_midnights_on_the_right_weekdays(
    now: dt.datetime, kind: WindowKind
) -> None:
    window = window_for(now, kind)
    start, end = window.start.astimezone(LONDON), window.end.astimezone(LONDON)
    assert start.time() == dt.time(0) and end.time() == dt.time(0)
    expected = {WEEKEND: (4, 1, 4), MIDWEEK: (1, 4, 3)}[window.kind]
    assert (start.weekday(), end.weekday(), (end.date() - start.date()).days) == expected
    hours = (window.end - window.start) / dt.timedelta(hours=1)
    assert hours in {24 * expected[2] - 1, 24 * expected[2], 24 * expected[2] + 1}


@given(instants)
def test_consecutive_windows_touch_and_alternate(now: dt.datetime) -> None:
    current = window_for(now)
    following = window_for(current.end)
    assert following.start == current.end
    assert following.kind is _other(current.kind)
    just_before = window_for(current.start - dt.timedelta(microseconds=1))
    assert just_before.end == current.start
    assert just_before.kind is _other(current.kind)


@given(instants, kinds)
def test_an_override_gives_that_kind_ending_after_now(now: dt.datetime, kind: WindowKind) -> None:
    window = window_for(now, kind)
    assert window.kind is kind
    assert window.end > now
    if now not in window:  # the next one: starts when the current window ends
        assert window.start == window_for(now).end
