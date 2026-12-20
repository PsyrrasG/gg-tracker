"""Tests for gg_tracker_stats.stats.team: per-team stats for one league."""

from datetime import date, time
from pathlib import Path

import pytest

from gg_tracker_stats.loader import load_matches
from gg_tracker_stats.models import League, Match
from gg_tracker_stats.stats.team import (
    Outcome,
    Run,
    TeamStats,
    Venue,
    league_team_stats,
    team_stats,
)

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


# --- Unit tests on small hand-made seasons ------------------------------------


def test_views_split_by_venue() -> None:
    matches = [
        m(1, "A", "B", 2, 1),  # A home, GG
        m(8, "C", "A", 0, 0),  # A away, NG
        m(15, "A", "C", 0, 3),  # A home, NG
    ]
    stats = team_stats(matches, "A")
    assert (stats.all.matches, stats.home.matches, stats.away.matches) == (3, 2, 1)
    assert stats.all.goals_for == 2
    assert stats.all.goals_against == 4
    assert stats.all.goals_for_per_match == pytest.approx(2 / 3)
    assert stats.home.goals_against_per_match == pytest.approx(4 / 2)
    assert stats.all.gg_pct == pytest.approx(100 / 3)
    assert stats.all.last5 == [NG, NG, GG]
    assert stats.all.current_run == Run(kind=NG, length=2)
    assert stats.all.no_score_streak == 2
    assert stats.all.no_concede_streak == 0
    assert stats.away.no_concede_streak == 1


def test_results_points_and_goal_difference_by_venue() -> None:
    matches = [
        m(1, "A", "B", 2, 1),  # home win
        m(8, "C", "A", 0, 0),  # away draw
        m(15, "A", "C", 0, 3),  # home loss
        m(22, "B", "A", 1, 4),  # away win
    ]
    stats = team_stats(matches, "A")
    figures = [
        (v.wins, v.draws, v.losses, v.points, v.goal_difference)
        for v in (stats.all, stats.home, stats.away)
    ]
    assert figures == [(2, 1, 1, 7, 1), (1, 0, 1, 3, -2), (1, 1, 0, 4, 3)]


def test_input_order_does_not_matter_date_then_kickoff() -> None:
    first = m(1, "A", "B", 1, 1, kickoff=time(12, 30))
    second = m(1, "C", "A", 2, 0, kickoff=time(17, 30))
    third = m(2, "A", "D", 0, 0)
    stats = team_stats([third, second, first], "A")
    assert stats.all.last5 == [NG, NG, GG]
    assert stats.last_match.opponent == "D"


def test_last_match_reports_opponent_venue_and_score_from_teams_view() -> None:
    stats = team_stats([m(1, "A", "B", 3, 0), m(8, "C", "A", 2, 1)], "A")
    last = stats.last_match
    assert (last.date, last.opponent, last.venue) == (date(2026, 9, 8), "C", Venue.AWAY)
    assert (last.goals_for, last.goals_against) == (1, 2)


def test_last5_keeps_only_five_newest_first() -> None:
    matches = [m(day, "A", "B", 1, 1 if day >= 5 else 0) for day in range(1, 8)]
    stats = team_stats(matches, "A")
    assert stats.all.last5 == [GG, GG, GG, NG, NG]
    assert stats.all.current_run == Run(kind=GG, length=3)


def test_empty_view_has_no_averages_or_run() -> None:
    stats = team_stats([m(1, "A", "B", 1, 0)], "A")
    away = stats.away
    assert away.matches == 0
    assert away.goals_for_per_match is None
    assert away.goals_against_per_match is None
    assert away.gg_pct is None
    assert away.current_run is None
    assert away.last5 == []
    assert (away.no_score_streak, away.no_concede_streak) == (0, 0)
    assert (away.wins, away.draws, away.losses, away.points, away.goal_difference) == (0,) * 5


def test_full_float_precision_is_kept() -> None:
    stats = team_stats([m(1, "A", "B", 1, 0), m(8, "A", "C", 0, 0), m(15, "A", "D", 0, 0)], "A")
    assert stats.all.goals_for_per_match == 1 / 3


def test_unknown_team_raises() -> None:
    with pytest.raises(ValueError, match="no matches for team 'Z'"):
        team_stats([m(1, "A", "B", 1, 0)], "Z")


def test_mixed_leagues_or_seasons_raise() -> None:
    other = m(2, "A", "C", 0, 0).model_copy(update={"league": League.D1})
    with pytest.raises(ValueError, match="one league and season"):
        league_team_stats([m(1, "A", "B", 1, 0), other])


def test_league_team_stats_covers_every_team_sorted_by_name() -> None:
    result = league_team_stats([m(1, "B", "A", 1, 0), m(8, "C", "A", 0, 0)])
    assert [s.team for s in result] == ["A", "B", "C"]
    assert all(isinstance(s, TeamStats) for s in result)
    assert league_team_stats([]) == []


# --- Regression on the frozen 2026-12-03 Premier League snapshot --------------


@pytest.fixture(scope="module")
def premier_league() -> list[Match]:
    return load_matches(SNAPSHOT / "E0.csv", League.E0, "2026-27")


def test_snapshot_arsenal(premier_league: list[Match]) -> None:
    s = team_stats(premier_league, "Arsenal")
    assert (s.all.matches, s.home.matches, s.away.matches) == (13, 6, 7)

    assert s.all.goals_for_per_match == pytest.approx(20 / 13)
    assert s.all.goals_against_per_match == pytest.approx(10 / 13)
    assert s.all.gg_pct == pytest.approx(100 * 5 / 13)
    assert s.all.current_run == Run(kind=GG, length=3)
    assert s.all.last5 == [GG, GG, GG, NG, NG]
    assert (s.all.no_score_streak, s.all.no_concede_streak) == (0, 0)

    assert s.home.last5 == [GG, NG, NG, GG, GG]
    assert s.home.current_run == Run(kind=GG, length=1)
    assert s.home.goals_for_per_match == pytest.approx(2.0)
    assert s.home.goals_against_per_match == pytest.approx(4 / 6)

    assert s.away.current_run == Run(kind=GG, length=2)
    assert s.away.goals_for_per_match == pytest.approx(8 / 7)
    assert s.away.goals_against_per_match == pytest.approx(6 / 7)

    last = s.last_match
    assert (last.opponent, last.venue) == ("Brentford", Venue.AWAY)
    assert (last.goals_for, last.goals_against) == (1, 1)


def test_snapshot_brighton(premier_league: list[Match]) -> None:
    s = team_stats(premier_league, "Brighton")
    assert s.all.matches == 13

    assert s.all.goals_for_per_match == pytest.approx(2.0)
    assert s.all.goals_against_per_match == pytest.approx(10 / 13)
    assert s.all.gg_pct == pytest.approx(100 * 2 / 13)
    assert s.all.current_run == Run(kind=NG, length=10)
    assert s.all.last5 == [NG] * 5

    assert s.home.current_run == Run(kind=NG, length=4)
    assert s.home.last5 == [NG, NG, NG, NG, GG]
    assert s.home.goals_for_per_match == pytest.approx(2.5)
    assert s.home.goals_against_per_match == pytest.approx(2 / 6)

    assert s.away.current_run == Run(kind=NG, length=6)
    assert s.away.goals_for_per_match == pytest.approx(11 / 7)
    assert s.away.goals_against_per_match == pytest.approx(8 / 7)

    assert (s.all.no_score_streak, s.home.no_score_streak, s.away.no_score_streak) == (3, 1, 2)
    assert (s.all.no_concede_streak, s.home.no_concede_streak, s.away.no_concede_streak) == (
        1,
        0,
        1,
    )


def test_snapshot_league_has_twenty_teams(premier_league: list[Match]) -> None:
    result = league_team_stats(premier_league)
    assert len(result) == 20
    assert sum(s.all.matches for s in result) == 2 * len(premier_league)
