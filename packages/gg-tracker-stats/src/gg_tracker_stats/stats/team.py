"""Per-team statistics for one league-season.

Each team gets three views of its season (all matches, home only, away only), all
computed by the same function. Figures are descriptive: runs and streaks describe what
has happened and say nothing about what happens next.

Data source: football-data.co.uk (https://www.football-data.co.uk/).
"""

import datetime as dt
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Final

from pydantic import BaseModel, Field

from gg_tracker_stats.models import League, Match

__all__ = [
    "LastMatch",
    "Outcome",
    "Run",
    "TeamStats",
    "Venue",
    "ViewStats",
    "chronological",
    "league_team_stats",
    "runs",
    "team_stats",
]

Count = Annotated[int, Field(ge=0)]

POINTS_PER_WIN: Final = 3


class Outcome(StrEnum):
    """Whether both teams scored in a match."""

    GG = "GG"
    NG = "NG"


class Venue(StrEnum):
    HOME = "home"
    AWAY = "away"


class Run(BaseModel, frozen=True, extra="forbid"):
    """The latest unbroken run of one outcome, counted back from the newest match."""

    kind: Outcome
    length: Annotated[int, Field(ge=1)]


class ViewStats(BaseModel, frozen=True, extra="forbid"):
    """One team's figures over a set of matches (all, home or away).

    Averages and gg_pct are None when the view has no matches. Floats keep full
    precision; rounding is left to whatever displays them.
    """

    matches: Count
    gg: Count = Field(description="Matches where both teams scored.")
    ng: Count = Field(description="Matches where at least one team failed to score.")
    goals_for: Count
    goals_against: Count
    goals_for_per_match: float | None
    goals_against_per_match: float | None
    gg_pct: float | None = Field(description="Share of matches that were GG, from 0 to 100.")
    current_run: Run | None
    last5: list[Outcome] = Field(description="Up to five latest outcomes, newest first.")
    no_score_streak: Count = Field(description="Latest consecutive matches without scoring.")
    no_concede_streak: Count = Field(description="Latest consecutive matches without conceding.")
    wins: Count
    draws: Count
    losses: Count
    points: Count = Field(description="3 per win and 1 per draw; no official deductions.")
    goal_difference: int = Field(description="Goals for minus goals against.")


class LastMatch(BaseModel, frozen=True, extra="forbid"):
    """A team's most recent match, seen from that team's side."""

    date: dt.date
    opponent: str
    venue: Venue
    goals_for: Count
    goals_against: Count


class TeamStats(BaseModel, frozen=True, extra="forbid"):
    team: str
    league: League
    season: str
    all: ViewStats
    home: ViewStats
    away: ViewStats
    last_match: LastMatch


@dataclass(frozen=True, slots=True)
class _Result:
    """One match from one team's point of view."""

    date: dt.date
    opponent: str
    venue: Venue
    goals_for: int
    goals_against: int

    @property
    def outcome(self) -> Outcome:
        return Outcome.GG if self.goals_for > 0 and self.goals_against > 0 else Outcome.NG


def league_team_stats(matches: Sequence[Match]) -> list[TeamStats]:
    """Stats for every team in one league-season, sorted by team name."""
    _check_one_league_season(matches)
    teams = {team for m in matches for team in (m.home_team, m.away_team)}
    return [team_stats(matches, team) for team in sorted(teams)]


def team_stats(matches: Sequence[Match], team: str) -> TeamStats:
    """Stats for one team from a league-season's matches, in any order.

    Matches are ordered by date, then kickoff time (a missing kickoff sorts first).
    """
    _check_one_league_season(matches)
    results = [_result(m, team) for m in chronological(matches) if team in _sides(m)]
    if not results:
        raise ValueError(f"no matches for team {team!r}")
    last = results[-1]
    return TeamStats(
        team=team,
        league=matches[0].league,
        season=matches[0].season,
        all=_view_stats(results),
        home=_view_stats([r for r in results if r.venue is Venue.HOME]),
        away=_view_stats([r for r in results if r.venue is Venue.AWAY]),
        last_match=LastMatch(
            date=last.date,
            opponent=last.opponent,
            venue=last.venue,
            goals_for=last.goals_for,
            goals_against=last.goals_against,
        ),
    )


def _view_stats(results: Sequence[_Result]) -> ViewStats:
    """The shared calculation behind the all, home and away views (oldest result first)."""
    played = len(results)
    newest_first = results[::-1]
    outcomes = [r.outcome for r in newest_first]
    gg = outcomes.count(Outcome.GG)
    goals_for = sum(r.goals_for for r in results)
    goals_against = sum(r.goals_against for r in results)
    all_runs = runs([r.outcome for r in results])
    wins = sum(r.goals_for > r.goals_against for r in results)
    draws = sum(r.goals_for == r.goals_against for r in results)
    return ViewStats(
        matches=played,
        gg=gg,
        ng=played - gg,
        goals_for=goals_for,
        goals_against=goals_against,
        goals_for_per_match=goals_for / played if played else None,
        goals_against_per_match=goals_against / played if played else None,
        gg_pct=100 * gg / played if played else None,
        current_run=all_runs[-1] if all_runs else None,
        last5=outcomes[:5],
        no_score_streak=_leading(newest_first, lambda r: r.goals_for == 0),
        no_concede_streak=_leading(newest_first, lambda r: r.goals_against == 0),
        wins=wins,
        draws=draws,
        losses=played - wins - draws,
        points=POINTS_PER_WIN * wins + draws,
        goal_difference=goals_for - goals_against,
    )


def _leading[T](items: Sequence[T], keep: Callable[[T], bool]) -> int:
    """How many items from the start satisfy keep, stopping at the first that doesn't."""
    count = 0
    for item in items:
        if not keep(item):
            break
        count += 1
    return count


def runs(outcomes: Sequence[Outcome]) -> list[Run]:
    """Split outcomes (oldest first) into unbroken runs of the same outcome, in order."""
    found: list[Run] = []
    for outcome in outcomes:
        if found and found[-1].kind is outcome:
            found[-1] = Run(kind=outcome, length=found[-1].length + 1)
        else:
            found.append(Run(kind=outcome, length=1))
    return found


def chronological(matches: Sequence[Match]) -> list[Match]:
    """Matches ordered by date, then kickoff time (a missing kickoff sorts first), then
    home and away team, so simultaneous kickoffs have a fixed order whatever the input
    order. (A team plays once per kickoff, so the tie-break never reorders a team's own
    matches.)"""
    return sorted(
        matches, key=lambda m: (m.date, m.kickoff or dt.time.min, m.home_team, m.away_team)
    )


def _sides(match: Match) -> tuple[str, str]:
    return match.home_team, match.away_team


def _result(match: Match, team: str) -> _Result:
    if match.home_team == team:
        return _Result(match.date, match.away_team, Venue.HOME, match.home_goals, match.away_goals)
    return _Result(match.date, match.home_team, Venue.AWAY, match.away_goals, match.home_goals)


def _check_one_league_season(matches: Sequence[Match]) -> None:
    if len({(m.league, m.season) for m in matches}) > 1:
        raise ValueError("matches must all come from one league and season")
