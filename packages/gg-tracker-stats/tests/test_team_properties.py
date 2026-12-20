"""Hypothesis property tests for per-team stats on generated seasons."""

from datetime import date, time, timedelta

from hypothesis import given
from hypothesis import strategies as st

from gg_tracker_stats.models import League, Match
from gg_tracker_stats.stats.team import TeamStats, ViewStats, league_team_stats

TEAMS = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]
SEASON_START = date(2026, 8, 1)


@st.composite
def matches(draw: st.DrawFn) -> Match:
    home, away = draw(st.lists(st.sampled_from(TEAMS), min_size=2, max_size=2, unique=True))
    return Match(
        league=League.E0,
        season="2026-27",
        date=SEASON_START + timedelta(days=draw(st.integers(0, 280))),
        kickoff=draw(st.none() | st.times(min_value=time(11), max_value=time(21))),
        home_team=home,
        away_team=away,
        home_goals=draw(st.integers(0, 6)),
        away_goals=draw(st.integers(0, 6)),
    )


seasons = st.lists(matches(), max_size=60)


def views(stats: TeamStats) -> list[ViewStats]:
    return [stats.all, stats.home, stats.away]


@given(seasons)
def test_gg_plus_ng_equals_matches(season: list[Match]) -> None:
    for stats in league_team_stats(season):
        for view in views(stats):
            assert view.gg + view.ng == view.matches
            if view.gg_pct is not None:
                assert 0 <= view.gg_pct <= 100


@given(seasons)
def test_home_plus_away_equals_all(season: list[Match]) -> None:
    for s in league_team_stats(season):
        for field in (
            "matches",
            "gg",
            "ng",
            "goals_for",
            "goals_against",
            "wins",
            "draws",
            "losses",
            "points",
            "goal_difference",
        ):
            assert getattr(s.home, field) + getattr(s.away, field) == getattr(s.all, field)


@given(seasons)
def test_run_length_is_within_matches(season: list[Match]) -> None:
    for stats in league_team_stats(season):
        for view in views(stats):
            if view.matches == 0:
                assert view.current_run is None
            else:
                assert view.current_run is not None
                assert 1 <= view.current_run.length <= view.matches
                assert view.last5[0] == view.current_run.kind


@given(seasons)
def test_last5_has_min_of_five_and_matches_items(season: list[Match]) -> None:
    for stats in league_team_stats(season):
        for view in views(stats):
            assert len(view.last5) == min(5, view.matches)


@given(seasons)
def test_streaks_are_within_matches(season: list[Match]) -> None:
    for stats in league_team_stats(season):
        for view in views(stats):
            assert 0 <= view.no_score_streak <= view.matches
            assert 0 <= view.no_concede_streak <= view.matches


@given(seasons)
def test_goals_for_equal_opponents_goals_against(season: list[Match]) -> None:
    all_stats = league_team_stats(season)
    assert sum(s.all.goals_for for s in all_stats) == sum(s.all.goals_against for s in all_stats)
    # Per team: what a team scored is what its opponents conceded to it.
    for s in all_stats:
        conceded_to_team = sum(
            m.away_goals if m.away_team == s.team else m.home_goals
            for m in season
            if s.team in (m.home_team, m.away_team)
        )
        assert s.all.goals_for == conceded_to_team
    # And every team plays twice per match, once in each venue view.
    assert sum(s.all.matches for s in all_stats) == 2 * len(season)
    assert sum(s.home.matches for s in all_stats) == len(season)


@given(seasons)
def test_points_and_results_add_up(season: list[Match]) -> None:
    all_stats = league_team_stats(season)
    for stats in all_stats:
        for view in views(stats):
            assert view.points == 3 * view.wins + view.draws
            assert view.wins + view.draws + view.losses == view.matches
            assert view.goal_difference == view.goals_for - view.goals_against
    # One team's win is another's loss, and a draw counts for both.
    assert sum(s.all.wins for s in all_stats) == sum(s.all.losses for s in all_stats)
    assert sum(s.all.draws for s in all_stats) % 2 == 0
    assert sum(s.all.goal_difference for s in all_stats) == 0
