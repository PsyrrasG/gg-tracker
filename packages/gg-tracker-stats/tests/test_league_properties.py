"""Hypothesis property tests for league overviews and GG % by matchday."""

from datetime import date, time, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gg_tracker_stats.models import League, Match
from gg_tracker_stats.stats.league import gg_by_matchday, league_overview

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


seasons = st.lists(matches(), min_size=1, max_size=60)


@given(seasons)
def test_home_draw_away_add_up_to_100(season: list[Match]) -> None:
    o = league_overview(season)
    assert o.home_win_pct + o.draw_pct + o.away_win_pct == pytest.approx(100)


@given(seasons)
def test_percentages_are_within_0_and_100(season: list[Match]) -> None:
    o = league_overview(season)
    for pct in (o.gg_pct, o.over25_pct, o.home_win_pct, o.draw_pct, o.away_win_pct):
        assert 0 <= pct <= 100
    for day in gg_by_matchday(season):
        assert 0 <= day.gg_pct <= 100


@given(seasons)
def test_longest_run_is_at_least_the_average(season: list[Match]) -> None:
    o = league_overview(season)
    assert o.gg_runs is not None or o.ng_runs is not None
    for record in (o.gg_runs, o.ng_runs):
        if record is not None:
            assert 1 <= record.average <= record.longest
            assert record.holders == sorted(set(record.holders))
            assert record.holders


@given(st.lists(matches(), max_size=60))
def test_matchday_matches_sum_to_total(season: list[Match]) -> None:
    assert sum(day.matches for day in gg_by_matchday(season)) == len(season)


@given(seasons)
def test_matchdays_are_numbered_without_gaps(season: list[Match]) -> None:
    days = gg_by_matchday(season)
    assert [d.matchday for d in days] == list(range(1, len(days) + 1))
    assert all(d.matches >= 1 for d in days)


@given(seasons)
def test_complete_matchdays_are_a_prefix(season: list[Match]) -> None:
    flags = [d.complete for d in gg_by_matchday(season)]
    first_incomplete = flags.index(False) if False in flags else len(flags)
    assert all(flags[:first_incomplete])
    assert not any(flags[first_incomplete:])


@given(seasons)
def test_match_matchdays_agree_with_gg_by_matchday(season: list[Match]) -> None:
    """One derivation: per-match matchdays add up to the chart's per-matchday counts."""
    from collections import Counter

    from gg_tracker_stats.stats.league import match_matchdays

    pairs = match_matchdays(season)
    assert Counter(repr(m) for m, _ in pairs) == Counter(repr(m) for m in season)
    played = Counter(day for _, day in pairs)
    gg = Counter(day for m, day in pairs if m.is_gg)
    days = gg_by_matchday(season)
    assert {d.matchday: d.matches for d in days if d.matches} == dict(played)
    assert all(d.gg == gg[d.matchday] for d in days)
