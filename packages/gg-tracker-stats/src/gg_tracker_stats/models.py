"""Core data models: leagues and matches.

Match data comes from football-data.co.uk (https://www.football-data.co.uk/).
"""

import datetime as dt
import re
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

__all__ = ["League", "Match"]


class League(StrEnum):
    """The four leagues we track, keyed by their football-data.co.uk division code."""

    E0 = "E0"
    SP1 = "SP1"
    I1 = "I1"
    D1 = "D1"

    @property
    def display_name(self) -> str:
        return _DISPLAY_NAMES[self]


_DISPLAY_NAMES: dict[League, str] = {
    League.E0: "Premier League",
    League.SP1: "La Liga",
    League.I1: "Serie A",
    League.D1: "Bundesliga",
}

_SEASON_RE = re.compile(r"^(\d{4})-(\d{2})$")

TeamName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Goals = Annotated[int, Field(ge=0)]


class Match(BaseModel, frozen=True, extra="forbid"):
    """One played match with its full-time (and optionally half-time) score."""

    league: League
    season: str = Field(description='Season such as "2024-25".')
    date: dt.date
    kickoff: dt.time | None = None
    home_team: TeamName
    away_team: TeamName
    home_goals: Goals
    away_goals: Goals
    home_ht_goals: Goals | None = None
    away_ht_goals: Goals | None = None

    @field_validator("season")
    @classmethod
    def _check_season(cls, value: str) -> str:
        found = _SEASON_RE.fullmatch(value)
        if found is None:
            raise ValueError(f'season must look like "2024-25", got {value!r}')
        start, end = int(found[1]), int(found[2])
        if (start + 1) % 100 != end:
            raise ValueError(f"season years must be consecutive, got {value!r}")
        return value

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.home_team == self.away_team:
            raise ValueError(f"a team cannot play itself: {self.home_team!r}")
        if (self.home_ht_goals is None) != (self.away_ht_goals is None):
            raise ValueError("half-time goals must be given for both teams or neither")
        ht_home, ht_away = self.home_ht_goals, self.away_ht_goals
        if (ht_home is not None and ht_home > self.home_goals) or (
            ht_away is not None and ht_away > self.away_goals
        ):
            raise ValueError("half-time goals cannot exceed full-time goals")
        return self

    @property
    def total_goals(self) -> int:
        """Goals scored by both teams at full time."""
        return self.home_goals + self.away_goals

    @property
    def is_gg(self) -> bool:
        """True when both teams scored ("GG"); False otherwise ("NG")."""
        return self.home_goals > 0 and self.away_goals > 0
