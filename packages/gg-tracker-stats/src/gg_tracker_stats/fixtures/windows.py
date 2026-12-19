"""Match windows: the weekend and the midweek, in Europe/London time (ADR-0015).

- weekend: Friday 00:00 up to Tuesday 00:00, London time (so through Monday 23:59);
- midweek: Tuesday 00:00 up to Friday 00:00, London time (so through Thursday 23:59).

Windows are half-open, ``[start, end)``. The two kinds tile the week, so every instant is
in exactly one window. Boundaries are London midnights converted to UTC: 00:00Z in
winter (GMT) and 23:00Z the day before in summer (BST). A window that spans a clock
change is an hour shorter or longer than usual. London midnight always exists and is
never ambiguous, because UK clocks change at 01:00 UTC.

These functions are pure: the caller passes in ``now``.
"""

import datetime as dt
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from zoneinfo import ZoneInfo

__all__ = ["LONDON", "TIMEZONE", "Window", "WindowKind", "window_for"]

TIMEZONE: Final = "Europe/London"
LONDON: Final = ZoneInfo(TIMEZONE)  # tzdata supplies it where the system has no tz database


class WindowKind(StrEnum):
    WEEKEND = "weekend"
    MIDWEEK = "midweek"


# (first weekday, length in days); Monday is 0.
_SHAPE: Final[dict[WindowKind, tuple[int, int]]] = {
    WindowKind.WEEKEND: (4, 4),  # Fri, Sat, Sun, Mon
    WindowKind.MIDWEEK: (1, 3),  # Tue, Wed, Thu
}


@dataclass(frozen=True)
class Window:
    """A match window. ``start`` and ``end`` are aware UTC datetimes; ``end`` is excluded."""

    kind: WindowKind
    start: dt.datetime
    end: dt.datetime

    def __contains__(self, instant: object) -> bool:
        if not isinstance(instant, dt.datetime):
            return False
        _check_aware(instant, "instant")
        return self.start <= instant < self.end


def _check_aware(value: dt.datetime, name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware, got {value.isoformat()}")


def _kind_on(weekday: int) -> WindowKind:
    return WindowKind.MIDWEEK if weekday in (1, 2, 3) else WindowKind.WEEKEND


def _london_midnight(day: dt.date) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(0), tzinfo=LONDON).astimezone(dt.UTC)


def _containing(now: dt.datetime) -> Window:
    local = now.astimezone(LONDON)
    kind = _kind_on(local.weekday())
    first_weekday, length = _SHAPE[kind]
    start_day = local.date() - dt.timedelta(days=(local.weekday() - first_weekday) % 7)
    return Window(
        kind=kind,
        start=_london_midnight(start_day),
        end=_london_midnight(start_day + dt.timedelta(days=length)),
    )


def window_for(now: dt.datetime, kind: WindowKind | None = None) -> Window:
    """The window for a run at ``now``.

    With no ``kind``: the window that contains ``now`` (Tue to Thu gives that week's
    midweek, Fri to Mon the current weekend). With a ``kind``: the window of that kind
    that contains ``now``, or else the next one, which starts when the current one ends.
    """
    _check_aware(now, "now")
    current = _containing(now)
    if kind is None or current.kind is kind:
        return current
    return _containing(current.end)
