"""League-wide statistics for one league-season: an overview and GG % by matchday.

Figures are descriptive. Runs say what has happened, not what happens next.
Matchdays are derived from the order matches were played; see
docs/adr/0003-matchday-derivation.md for the rule and its limits.

Data source: football-data.co.uk (https://www.football-data.co.uk/).
"""

import datetime as dt
from collections import Counter, defaultdict
from collections.abc import Sequence
from typing import Annotated

from pydantic import BaseModel, Field

from gg_tracker_stats.models import League, Match
from gg_tracker_stats.stats.team import Outcome, chronological, runs

__all__ = [
    "LeagueOverview",
    "MatchdayStats",
    "RunRecord",
    "gg_by_matchday",
    "league_overview",
    "match_matchdays",
]

Count = Annotated[int, Field(ge=0)]
Positive = Annotated[int, Field(ge=1)]
Pct = Annotated[float, Field(ge=0, le=100)]


class RunRecord(BaseModel, frozen=True, extra="forbid"):
    """League-wide summary of every team's runs of one outcome over the season.

    A run is a team's unbroken stretch of matches with the same GG/NG outcome.
    """

    kind: Outcome
    longest: Positive
    holders: list[str] = Field(description="Teams with a run of the longest length, sorted.")
    average: float = Field(description="Mean length over all runs of this kind, all teams.")


class LeagueOverview(BaseModel, frozen=True, extra="forbid"):
    """Season-to-date figures for one league. Percentages run from 0 to 100."""

    league: League
    season: str
    matches: Positive
    last_date: dt.date
    gg_pct: Pct
    goals_per_match: float
    over25_pct: Pct = Field(description="Share of matches with three or more goals.")
    home_win_pct: Pct
    draw_pct: Pct
    away_win_pct: Pct
    gg_runs: RunRecord | None = Field(description="None if no team has had a GG match.")
    ng_runs: RunRecord | None = Field(description="None if no team has had an NG match.")


class MatchdayStats(BaseModel, frozen=True, extra="forbid"):
    """GG figures for one derived matchday."""

    matchday: Positive
    matches: Positive
    gg: Count
    gg_pct: Pct
    teams_done: Count = Field(description="Teams that have played at least this many games.")
    teams: Positive
    complete: bool = Field(description="True when every team has played this many games.")


def league_overview(matches: Sequence[Match]) -> LeagueOverview:
    """Overview of one league-season from its played matches, in any order."""
    _check(matches)
    played = len(matches)
    home_wins = sum(m.home_goals > m.away_goals for m in matches)
    draws = sum(m.home_goals == m.away_goals for m in matches)
    away_wins = played - home_wins - draws
    by_team = _outcomes_by_team(matches)
    return LeagueOverview(
        league=matches[0].league,
        season=matches[0].season,
        matches=played,
        last_date=max(m.date for m in matches),
        gg_pct=100 * sum(m.is_gg for m in matches) / played,
        goals_per_match=sum(m.total_goals for m in matches) / played,
        over25_pct=100 * sum(m.total_goals > 2 for m in matches) / played,
        home_win_pct=100 * home_wins / played,
        draw_pct=100 * draws / played,
        away_win_pct=100 * away_wins / played,
        gg_runs=_run_record(by_team, Outcome.GG),
        ng_runs=_run_record(by_team, Outcome.NG),
    )


def gg_by_matchday(matches: Sequence[Match]) -> list[MatchdayStats]:
    """GG count and share per derived matchday, from matchday 1 up to the latest.

    A match's matchday is the later of the two teams' game numbers, counting each
    team's games in date then kickoff order. A matchday is complete once every team
    has played at least that many games. Matchdays never have gaps: the first match in
    which any team plays its n-th game always lands on matchday n.
    """
    if not matches:
        return []
    _check(matches)
    games: Counter[str] = Counter()
    played: Counter[int] = Counter()
    gg: Counter[int] = Counter()
    for m, matchday in match_matchdays(matches):
        games[m.home_team] += 1
        games[m.away_team] += 1
        played[matchday] += 1
        gg[matchday] += m.is_gg
    teams = len(games)
    days: list[MatchdayStats] = []
    for matchday in range(1, max(played) + 1):
        done = sum(count >= matchday for count in games.values())
        days.append(
            MatchdayStats(
                matchday=matchday,
                matches=played[matchday],
                gg=gg[matchday],
                gg_pct=100 * gg[matchday] / played[matchday],
                teams_done=done,
                teams=teams,
                complete=done == teams,
            )
        )
    return days


def _outcomes_by_team(matches: Sequence[Match]) -> dict[str, list[Outcome]]:
    by_team: defaultdict[str, list[Outcome]] = defaultdict(list)
    for m in chronological(matches):
        outcome = Outcome.GG if m.is_gg else Outcome.NG
        by_team[m.home_team].append(outcome)
        by_team[m.away_team].append(outcome)
    return by_team


def _run_record(by_team: dict[str, list[Outcome]], kind: Outcome) -> RunRecord | None:
    lengths: list[tuple[int, str]] = [
        (run.length, team)
        for team, outcomes in by_team.items()
        for run in runs(outcomes)
        if run.kind is kind
    ]
    if not lengths:
        return None
    longest = max(length for length, _ in lengths)
    return RunRecord(
        kind=kind,
        longest=longest,
        holders=sorted({team for length, team in lengths if length == longest}),
        average=sum(length for length, _ in lengths) / len(lengths),
    )


def match_matchdays(matches: Sequence[Match]) -> list[tuple[Match, int]]:
    """Each match with its derived matchday (ADR-0003), in `chronological` order.

    The matchday is the later of the two teams' game numbers, counting each team's games
    in date then kickoff order. gg_by_matchday and the matches export both use this, so
    a match's matchday is the same everywhere.
    """
    if not matches:
        return []
    _check(matches)
    games: Counter[str] = Counter()
    found: list[tuple[Match, int]] = []
    for m in chronological(matches):
        games[m.home_team] += 1
        games[m.away_team] += 1
        found.append((m, max(games[m.home_team], games[m.away_team])))
    return found


def _check(matches: Sequence[Match]) -> None:
    if not matches:
        raise ValueError("no matches to summarise")
    if len({(m.league, m.season) for m in matches}) > 1:
        raise ValueError("matches must all come from one league and season")
