"""Tests for gg_tracker_stats.stats.league: league overview and GG % by matchday."""

from datetime import date, time
from pathlib import Path

import pytest

from gg_tracker_stats.loader import load_matches
from gg_tracker_stats.models import League, Match
from gg_tracker_stats.stats.league import (
    MatchdayStats,
    RunRecord,
    gg_by_matchday,
    league_overview,
)
from gg_tracker_stats.stats.team import Outcome, Run, runs

SNAPSHOT = Path(__file__).parent / "fixtures" / "snapshot_2026-12-03"
GG, NG = Outcome.GG, Outcome.NG


def m(
    day: int,
    home: str,
    away: str,
    home_goals: int,
    away_goals: int,
    kickoff: time | None = None,
) -> Match:
    return Match(
        league=League.E0,
        season="2026-27",
        date=date(2026, 9, day),
        kickoff=kickoff,
        home_team=home,
        away_team=away,
        home_goals=home_goals,
        away_goals=away_goals,
    )


# --- runs (shared with team stats) ---------------------------------------------


def test_runs_split_outcomes_into_unbroken_stretches() -> None:
    assert runs([GG, GG, NG, GG, NG, NG, NG]) == [
        Run(kind=GG, length=2),
        Run(kind=NG, length=1),
        Run(kind=GG, length=1),
        Run(kind=NG, length=3),
    ]
    assert runs([]) == []


# --- league_overview -----------------------------------------------------------


def test_overview_basic_rates() -> None:
    matches = [
        m(1, "A", "B", 2, 1),  # home win, GG, over 2.5
        m(2, "C", "D", 0, 0),  # draw, NG
        m(3, "B", "C", 0, 2),  # away win, NG
        m(4, "D", "A", 1, 1),  # draw, GG
    ]
    o = league_overview(matches)
    assert (o.league, o.season, o.matches, o.last_date) == (
        League.E0,
        "2026-27",
        4,
        date(2026, 9, 4),
    )
    assert o.gg_pct == 50.0
    assert o.over25_pct == 25.0
    assert o.goals_per_match == 7 / 4
    assert (o.home_win_pct, o.draw_pct, o.away_win_pct) == (25.0, 50.0, 25.0)


def test_overview_runs_cover_every_team() -> None:
    # A: GG GG GG, B: GG NG, C: GG NG NG, D: GG
    matches = [
        m(1, "A", "B", 1, 1),
        m(2, "A", "C", 2, 1),
        m(3, "B", "C", 0, 0),
        m(4, "D", "A", 1, 1),
        m(5, "C", "B", 3, 0),  # B and C: NG
    ]
    o = league_overview(matches)
    # GG runs: A 3, B 1, C 1, D 1; NG runs: B 2, C 2.
    assert o.gg_runs == RunRecord(kind=GG, longest=3, holders=["A"], average=6 / 4)
    assert o.ng_runs == RunRecord(kind=NG, longest=2, holders=["B", "C"], average=2.0)


def test_overview_with_no_gg_match_has_no_gg_runs() -> None:
    o = league_overview([m(1, "A", "B", 1, 0)])
    assert o.gg_runs is None
    assert o.ng_runs == RunRecord(kind=NG, longest=1, holders=["A", "B"], average=1.0)


def test_overview_rejects_empty_and_mixed_input() -> None:
    with pytest.raises(ValueError, match="no matches"):
        league_overview([])
    other = m(2, "A", "C", 0, 0).model_copy(update={"season": "2025-26"})
    with pytest.raises(ValueError, match="one league and season"):
        league_overview([m(1, "A", "B", 1, 0), other])


# --- gg_by_matchday ------------------------------------------------------------


def test_matchday_is_the_later_of_the_two_teams_game_numbers() -> None:
    matches = [
        m(1, "A", "B", 1, 1),  # A1 B1 -> md1
        m(1, "C", "D", 0, 0, kickoff=time(15)),  # C1 D1 -> md1
        m(8, "A", "C", 1, 0),  # A2 C2 -> md2
        m(9, "A", "D", 2, 2),  # A3 D2 -> md3 (B has only played once)
    ]
    days = gg_by_matchday(matches)
    assert days == [
        MatchdayStats(
            matchday=1, matches=2, gg=1, gg_pct=50.0, teams_done=4, teams=4, complete=True
        ),
        MatchdayStats(
            matchday=2, matches=1, gg=0, gg_pct=0.0, teams_done=3, teams=4, complete=False
        ),
        MatchdayStats(
            matchday=3, matches=1, gg=1, gg_pct=100.0, teams_done=1, teams=4, complete=False
        ),
    ]


def test_matchday_order_uses_kickoff_within_a_day() -> None:
    early = m(1, "A", "B", 1, 1, kickoff=time(12, 30))
    late = m(1, "A", "C", 0, 0, kickoff=time(20))
    days = gg_by_matchday([late, early])
    assert [(d.matchday, d.gg) for d in days] == [(1, 1), (2, 0)]


def test_a_team_ahead_of_the_rest_pushes_its_match_to_a_later_matchday() -> None:
    matches = [
        m(1, "B", "C", 0, 0),  # B1 C1 -> md1
        m(2, "B", "C", 0, 0),  # B2 C2 -> md2
        m(3, "A", "B", 1, 1),  # A1 B3 -> md3
    ]
    days = gg_by_matchday(matches)
    # After three matches A has played 1, B 3, C 2.
    assert [(d.matchday, d.matches, d.teams_done) for d in days] == [
        (1, 1, 3),
        (2, 1, 2),
        (3, 1, 1),
    ]


def test_no_matches_means_no_matchdays() -> None:
    assert gg_by_matchday([]) == []


# --- Regression on the frozen 2026-12-03 snapshot ------------------------------


def load(league: League) -> list[Match]:
    return load_matches(SNAPSHOT / f"{league.value}.csv", league, "2026-27")


def test_snapshot_premier_league() -> None:
    matches = load(League.E0)
    o = league_overview(matches)
    assert o.matches == 130
    assert o.last_date == date(2026, 12, 3)
    assert o.gg_pct == pytest.approx(100 * 66 / 130)
    assert o.over25_pct == pytest.approx(100 * 63 / 130)
    assert o.goals_per_match == pytest.approx(2.75, abs=0.005)
    assert o.home_win_pct == pytest.approx(43, abs=0.5)
    assert o.draw_pct == pytest.approx(28, abs=0.5)
    assert o.away_win_pct == pytest.approx(28, abs=0.5)
    assert o.gg_runs is not None
    assert (o.gg_runs.longest, o.gg_runs.holders) == (5, ["Fulham", "Ipswich"])
    assert o.gg_runs.average == pytest.approx(1.9, abs=0.05)
    assert o.ng_runs is not None
    assert (o.ng_runs.longest, o.ng_runs.holders) == (10, ["Brighton"])
    assert o.ng_runs.average == pytest.approx(1.9, abs=0.05)

    days = gg_by_matchday(matches)
    assert len(days) == 13
    assert all(d.complete and d.matches == 10 and d.teams == 20 for d in days)
    assert [days[i - 1].gg for i in (1, 2, 3, 12, 13)] == [4, 6, 6, 6, 7]


def test_snapshot_la_liga() -> None:
    matches = load(League.SP1)
    o = league_overview(matches)
    assert o.matches == 141
    assert o.gg_pct == pytest.approx(100 * 81 / 141)
    assert o.over25_pct == pytest.approx(100 * 80 / 141)
    assert o.goals_per_match == pytest.approx(2.94, abs=0.005)
    assert o.gg_runs is not None
    assert (o.gg_runs.longest, o.gg_runs.holders) == (8, ["Vallecano"])
    assert o.ng_runs is not None
    assert (o.ng_runs.longest, o.ng_runs.holders) == (5, ["Elche", "Vallecano"])

    days = gg_by_matchday(matches)
    assert all(d.complete for d in days[:13])
    assert (days[13].matchday, days[13].complete, days[13].teams_done, days[13].teams) == (
        14,
        False,
        18,
        20,
    )
    assert (days[14].matchday, days[14].complete, days[14].teams_done) == (15, False, 4)
    assert len(days) == 15


def test_snapshot_serie_a() -> None:
    o = league_overview(load(League.I1))
    assert o.matches == 130
    assert o.gg_pct == pytest.approx(100 * 70 / 130)
    assert o.over25_pct == pytest.approx(100 * 78 / 130)
    assert o.goals_per_match == pytest.approx(3.08, abs=0.005)
    assert o.gg_runs is not None
    assert (o.gg_runs.longest, o.gg_runs.holders) == (9, ["Fiorentina"])
    assert o.ng_runs is not None
    assert (o.ng_runs.longest, o.ng_runs.holders) == (4, ["Como", "Juventus", "Venezia"])


def test_snapshot_bundesliga() -> None:
    matches = load(League.D1)
    o = league_overview(matches)
    assert o.matches == 99
    assert o.gg_pct == pytest.approx(100 * 58 / 99)
    assert o.over25_pct == pytest.approx(100 * 69 / 99)
    assert o.goals_per_match == pytest.approx(3.46, abs=0.005)
    assert o.gg_runs is not None
    assert (o.gg_runs.longest, o.gg_runs.holders) == (9, ["Augsburg"])
    assert o.ng_runs is not None
    assert o.ng_runs.longest == 3
    assert len(o.ng_runs.holders) == 8

    days = gg_by_matchday(matches)
    assert len(days) == 11
    assert all(d.complete and d.matches == 9 and d.teams == 18 for d in days)
