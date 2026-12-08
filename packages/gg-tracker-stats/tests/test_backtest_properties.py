"""Hypothesis property tests for the backtest on generated seasons and rules."""

from datetime import date, time, timedelta

from hypothesis import given
from hypothesis import strategies as st

from gg_tracker_stats.backtest import (
    Rule,
    SideRule,
    StreakRange,
    evaluate_season,
    run_backtest,
)
from gg_tracker_stats.models import League, Match

TEAMS = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]
SEASON_START = date(2026, 8, 1)


@st.composite
def matches(draw: st.DrawFn, first_day: int = 0, last_day: int = 280) -> Match:
    home, away = draw(st.lists(st.sampled_from(TEAMS), min_size=2, max_size=2, unique=True))
    return Match(
        league=League.E0,
        season="2026-27",
        date=SEASON_START + timedelta(days=draw(st.integers(first_day, last_day))),
        kickoff=draw(st.none() | st.times(min_value=time(11), max_value=time(21))),
        home_team=home,
        away_team=away,
        home_goals=draw(st.integers(0, 4)),
        away_goals=draw(st.integers(0, 4)),
    )


seasons = st.lists(matches(), max_size=60)
averages = st.none() | st.sampled_from([0.0, 0.5, 1.0, 1.5, 2.0])


@st.composite
def streak_ranges(draw: st.DrawFn) -> StreakRange | None:
    if draw(st.booleans()):
        return None
    low = draw(st.none() | st.integers(0, 3))
    high = draw(st.none() | st.integers(low or 0, 5))
    return StreakRange(min=low, max=high)


@st.composite
def side_rules(draw: st.DrawFn) -> SideRule:
    return SideRule(
        gf_per_match_above=draw(averages),
        ga_per_match_above=draw(averages),
        no_score_streak=draw(streak_ranges()),
        no_concede_streak=draw(streak_ranges()),
        ng_run_min=draw(st.none() | st.integers(1, 3)),
    )


@st.composite
def rules(draw: st.DrawFn) -> Rule:
    return Rule(
        min_matches_played=draw(st.integers(1, 4)),
        view=draw(st.sampled_from(["all", "venue"])),
        home=draw(side_rules()),
        away=draw(side_rules()),
    )


@given(st.lists(matches(0, 140), max_size=40), st.lists(matches(141, 280), max_size=40), rules())
def test_appending_later_matches_never_changes_earlier_decisions(
    early: list[Match], late: list[Match], rule: Rule
) -> None:
    before = evaluate_season(early, rule)
    after = evaluate_season(early + late, rule)[: len(before)]
    assert after == before


@given(seasons, rules())
def test_hits_within_selected_within_eligible(season: list[Match], rule: Rule) -> None:
    result = run_backtest([season], rule)
    for s in (result.overall, *result.by_league.values(), *result.by_season.values()):
        assert 0 <= s.hits <= s.selected <= s.eligible


@given(seasons, rules())
def test_interval_contains_hit_rate(season: list[Match], rule: Rule) -> None:
    s = run_backtest([season], rule).overall
    if s.selected == 0:
        assert s.hit_rate is None
        assert s.interval is None
    else:
        assert s.hit_rate is not None
        assert s.interval is not None
        assert 0 <= s.interval.low <= s.hit_rate <= s.interval.high <= 1


@given(seasons, st.integers(1, 4), st.sampled_from(["all", "venue"]))
def test_always_true_rule_selects_every_eligible_match(
    season: list[Match], min_played: int, view: str
) -> None:
    rule = Rule.model_validate({"min_matches_played": min_played, "view": view})
    s = run_backtest([season], rule).overall
    assert s.selected == s.eligible
    assert s.hit_rate == s.baseline_rate


@given(rules())
def test_rules_round_trip_through_json(rule: Rule) -> None:
    assert Rule.model_validate_json(rule.model_dump_json()) == rule
