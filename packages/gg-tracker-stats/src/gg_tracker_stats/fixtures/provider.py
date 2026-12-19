"""The interface every fixture provider implements (ADR-0015).

A provider fetches one competition's fixtures for a window and returns them in a
provider-neutral shape: the provider's team ids and names, kick-off in UTC, and our own
status. It drops matches that won't be played or have no normal result (cancelled,
awarded, suspended); matches that have kicked off are dropped by ``build``, against
``now``, not by the provider's current status. It fails loudly (``ProviderError``) on
anything it doesn't understand. Mapping teams to ours, clipping to the window and
sorting happen later, in ``build``, the same way for every provider.
"""

import datetime as dt
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from gg_tracker_stats.fixtures.competitions import Competition, ProviderName
from gg_tracker_stats.fixtures.windows import Window

__all__ = [
    "FixtureProvider",
    "FixtureStatus",
    "ProviderError",
    "ProviderFixture",
    "ProviderTeam",
]


class FixtureStatus(StrEnum):
    """Ours, not the provider's: what a reader needs to know about an upcoming match."""

    SCHEDULED = "scheduled"
    POSTPONED = "postponed"


class ProviderError(Exception):
    """The provider couldn't be reached or answered something we don't understand.

    Messages never contain credentials.
    """


@dataclass(frozen=True)
class ProviderTeam:
    id: str
    name: str


@dataclass(frozen=True)
class ProviderFixture:
    kickoff: dt.datetime
    """Aware, UTC."""
    status: FixtureStatus
    time_confirmed: bool
    """False while the provider has only a provisional date or time."""
    matchday: int | None
    home: ProviderTeam
    away: ProviderTeam


class FixtureProvider(Protocol):
    @property
    def name(self) -> ProviderName: ...

    def fetch(self, competition: Competition, window: Window) -> list[ProviderFixture]:
        """Fixtures that may fall in the window (at least every one that does)."""
        ...
