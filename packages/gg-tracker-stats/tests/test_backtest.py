"""Tests for gg_tracker_stats.backtest, on small seasons worked out by hand."""

import math
from datetime import date, time, timedelta

import pytest
from pydantic import ValidationError

from gg_tracker_stats.backtest import (
    Rule,
    SideRule,
    StreakRange,
    evaluate_season,
    run_backtest,
    wilson_interval,
)
from gg_tracker_stats.models import League, Match

START = date(2026, 8, 1)


def m(
    day: int,
    home: str,
    away: str,
    home_goals: int,
    away_goals: int,
    *,
    kickoff: time | None = None,
    league: League = League.E0,
    season: str = "2026-27",
) -> Match:
    return Match(
        league=league,
        season=season,
        date=START + timedelta(days=day),
        kickoff=kickoff,
        home_team=home,
        away_team=away,
        home_goals=home_goals,
        away_goals=away_goals,
    )


# --- The worked example ---------------------------------------------------------
#
# Rule: min_matches_played=2; both sides gf_per_match_above=1.0 and
# ga_per_match_above=0.5 (strictly greater than). Each team's figures come only from
# its EARLIER matches this season.
#
#  Rd  Match        Result  GG?  Prior figures (GF/match, GA/match) before the match
#  --  -----------  ------  ---  ----------------------------------------------------
#  1   A v B        2-1     GG   no prior matches                    -> not eligible
#  1   C v D        0-0     NG   no prior matches                    -> not eligible
#  2   A v C        1-0     NG   1 prior match each                  -> not eligible
#  2   B v D        3-2     GG   1 prior match each                  -> not eligible
#  3   D v A        1-1     GG   D 2/2=1.0 (not > 1.0), 3/2  A 3/2, 1/2=0.5 (not > 0.5)
#                                                                    -> eligible, not selected
#  3   C v B        0-2     NG   C 0/2, 1/2                  B 4/2, 4/2
#                                                                    -> eligible, not selected
#  4   A v B        1-1     GG   A 4/3, 2/3                  B 6/3, 4/3
#                                                                    -> SELECTED, hit
#  4   C v D        1-0     NG   C 0/3, 3/3                  D 3/3=1.0, 4/3
#                                                                    -> eligible, not selected
#  5   B v A        2-0     NG   B 7/4, 5/4                  A 5/4, 3/4
#                                                                    -> SELECTED, miss
#  5   D v C        0-0     NG   D 3/4, 5/4                  C 1/4, 3/4
#                                                                    -> eligible, not selected
#
#  Eligible: rounds 3-5 = 6 matches, of which GG: D v A, A v B = 2  -> baseline 2/6 = 1/3
#  Selected: A v B (rd 4), B v A (rd 5) = 2, hits 1                 -> hit rate 1/2
#  Break-even decimal odds: 1 / (1/2) = 2.0
#  Wilson 95 % for 1 of 2 (z = 1.95996, z^2 = 3.84146):
#    centre = (0.5 + z^2/4) / (1 + z^2/2) = 1.46036 / 2.92073 = 0.5
#    half   = z * sqrt(0.25/2 + z^2/16) / 2.92073 = 1.95996 * 0.60423 / 2.92073 = 0.40547
#    interval = 0.5 -/+ 0.40547 = (0.09453, 0.90547)

WORKED_RULE = Rule(
    min_matches_played=2,
    home=SideRule(gf_per_match_above=1.0, ga_per_match_above=0.5),
    away=SideRule(gf_per_match_above=1.0, ga_per_match_above=0.5),
)
WORKED_SEASON = [
    m(0, "A", "B", 2, 1),
    m(0, "C", "D", 0, 0),
    m(7, "A", "C", 1, 0),
    m(7, "B", "D", 3, 2),
    m(14, "D", "A", 1, 1),
    m(14, "C", "B", 0, 2),
    m(21, "A", "B", 1, 1),
    m(21, "C", "D", 1, 0),
    m(28, "B", "A", 2, 0),
    m(28, "D", "C", 0, 0),
]


def test_worked_example_decisions() -> None:
    decisions = evaluate_season(WORKED_SEASON, WORKED_RULE)
    assert [d.eligible for d in decisions] == [False] * 4 + [True] * 6
    selected = [(d.match.home_team, d.match.away_team, d.hit) for d in decisions if d.selected]
    assert selected == [("A", "B", True), ("B", "A", False)]


def test_worked_example_summary() -> None:
    result = run_backtest([WORKED_SEASON], WORKED_RULE)
    s = result.overall
    assert (s.eligible, s.selected, s.hits) == (6, 2, 1)
    assert s.hit_rate == 0.5
    assert s.baseline_rate == pytest.approx(1 / 3)
    assert s.break_even_odds == 2.0
    assert s.interval is not None
    assert s.interval.low == pytest.approx(0.09453, abs=1e-5)
    assert s.interval.high == pytest.approx(0.90547, abs=1e-5)
    assert result.rule == WORKED_RULE


def test_input_order_does_not_change_decisions() -> None:
    # Same-day matches with no kickoff keep their input order, so compare per match.
    shuffled = WORKED_SEASON[::-1]
    forward = {(d.match, d.selected) for d in evaluate_season(WORKED_SEASON, WORKED_RULE)}
    backward = {(d.match, d.selected) for d in evaluate_season(shuffled, WORKED_RULE)}
    assert forward == backward


# --- Wilson interval ------------------------------------------------------------


def test_wilson_interval_known_value() -> None:
    # 5 of 10: centre (0.5 + 0.19207) / 1.38415 = 0.5,
    # half 1.95996 * sqrt(0.025 + 0.0096037) / 1.38415 = 0.26341 -> (0.23659, 0.76341)
    interval = wilson_interval(5, 10)
    assert interval.low == pytest.approx(0.23659, abs=1e-5)
    assert interval.high == pytest.approx(0.76341, abs=1e-5)


def test_wilson_interval_edges_stay_in_0_1() -> None:
    assert wilson_interval(0, 4).low == 0.0
    assert wilson_interval(4, 4).high == pytest.approx(1.0)
    with pytest.raises(ValueError, match="at least one trial"):
        wilson_interval(0, 0)
    with pytest.raises(ValueError, match="between 0 and n"):
        wilson_interval(5, 4)


def test_nothing_selected_gives_no_rates() -> None:
    rule = Rule(min_matches_played=2, home=SideRule(gf_per_match_above=99))
    s = run_backtest([WORKED_SEASON], rule).overall
    assert (s.eligible, s.selected, s.hits) == (6, 0, 0)
    assert (s.hit_rate, s.interval, s.break_even_odds) == (None, None, None)
    assert s.baseline_rate == pytest.approx(1 / 3)


def test_zero_hits_has_no_break_even_odds() -> None:
    # Home sides' GF/match in eligible matches: rd 3 D 1.0, C 0; rd 4 A 4/3, C 0;
    # rd 5 B 7/4, D 3/4. Only B (1.75 > 1.5) qualifies, and B v A finished 2-0: a miss.
    # Wilson for 0 of 1: centre = half = (z^2/2) / (1 + z^2) = 1.92073 / 4.84146 = 0.39673
    #   -> (0.0, 0.79345)
    rule = Rule(min_matches_played=2, home=SideRule(gf_per_match_above=1.5))
    s = run_backtest([WORKED_SEASON], rule).overall
    assert (s.selected, s.hits, s.hit_rate, s.break_even_odds) == (1, 0, 0.0, None)
    assert s.interval is not None
    assert s.interval.low == 0.0
    assert s.interval.high == pytest.approx(0.79345, abs=1e-5)


def test_no_eligible_match_gives_no_baseline() -> None:
    s = run_backtest([WORKED_SEASON], Rule(min_matches_played=10)).overall
    assert (s.eligible, s.baseline_rate) == (0, None)


# --- Conditions -----------------------------------------------------------------


def test_thresholds_are_strictly_greater_than() -> None:
    # Before rd 3, A has 3 goals in 2 matches = exactly 1.5.
    at = Rule(min_matches_played=2, away=SideRule(gf_per_match_above=1.5))
    below = Rule(min_matches_played=2, away=SideRule(gf_per_match_above=1.49))
    d_v_a = next(
        d
        for d in evaluate_season(WORKED_SEASON, at)
        if d.match.date.day == 15 and d.match.home_team == "D"
    )
    assert (d_v_a.match.home_team, d_v_a.eligible, d_v_a.selected) == ("D", True, False)
    assert next(d for d in evaluate_season(WORKED_SEASON, below) if d.match == d_v_a.match).selected


def test_venue_view_uses_only_home_or_away_games() -> None:
    season = [
        m(0, "A", "B", 3, 0),  # A home: scored 3
        m(7, "C", "A", 2, 0),  # A away: scored 0
        m(14, "A", "D", 1, 1),  # A home again
        m(21, "B", "A", 0, 0),  # A away again
    ]
    rule = Rule(
        min_matches_played=1,
        view="venue",
        home=SideRule(gf_per_match_above=2.0),  # home team's HOME GF/match
    )
    decisions = {(d.match.home_team, d.match.away_team): d for d in evaluate_season(season, rule)}
    # A v D: A's home record is 1 match, 3 GF -> 3.0 > 2.0; D has 0 away matches, so not
    # eligible. With view="all", D has 0 matches of any kind, also not eligible.
    assert not decisions[("A", "D")].eligible
    # B v A: B's home record is empty (B's only game was away) -> not eligible in venue view.
    assert not decisions[("B", "A")].eligible
    # C v A: C's home record is empty -> not eligible.
    assert not decisions[("C", "A")].eligible

    all_view = rule.model_copy(update={"view": "all"})
    by_all = {(d.match.home_team, d.match.away_team): d for d in evaluate_season(season, all_view)}
    # B v A in the all view: B has 1 match (0 GF) -> eligible, but 0.0 is not > 2.0.
    assert by_all[("B", "A")].eligible
    assert not by_all[("B", "A")].selected


def test_venue_view_selects_on_home_record_only() -> None:
    season = [
        m(0, "A", "B", 3, 0),  # A home 3 GF
        m(7, "C", "A", 2, 0),  # A away 0 GF -> all-view GF/match 1.5
        m(14, "D", "B", 1, 1),  # B away
        m(21, "A", "B", 1, 1),  # A home (1 prior home game, 3.0), B away (2 prior away)
    ]
    side = SideRule(gf_per_match_above=2.0)
    venue = Rule(min_matches_played=1, view="venue", home=side)
    every = Rule(min_matches_played=1, view="all", home=side)
    last_venue = evaluate_season(season, venue)[-1]
    last_all = evaluate_season(season, every)[-1]
    assert (last_venue.eligible, last_venue.selected, last_venue.hit) == (True, True, True)
    assert (last_all.eligible, last_all.selected) == (True, False)  # 1.5 is not > 2.0


def test_streak_ranges_are_inclusive() -> None:
    # Home sides' current no-score streak (latest matches without a goal) before kickoff:
    #   rd 3 D: GF 0, 2          -> 0
    #   rd 3 C: GF 0, 0          -> 2
    #   rd 4 A: GF 2, 1, 1       -> 0
    #   rd 4 C: GF 0, 0, 0       -> 3
    #   rd 5 B: GF 1, 3, 2, 1    -> 0
    #   rd 5 D: GF 0, 2, 1, 0    -> 1
    # Range [1, 1] picks D v C; range [2, open] picks C v B and C v D.
    rule = Rule(min_matches_played=2, home=SideRule(no_score_streak=StreakRange(min=1, max=1)))
    selected = [d.match for d in evaluate_season(WORKED_SEASON, rule) if d.selected]
    assert [(x.home_team, x.away_team) for x in selected] == [("D", "C")]
    wider = Rule(min_matches_played=2, home=SideRule(no_score_streak=StreakRange(min=2)))
    selected = [d.match for d in evaluate_season(WORKED_SEASON, wider) if d.selected]
    assert [(x.home_team, x.away_team) for x in selected] == [("C", "B"), ("C", "D")]


def test_no_concede_streak_and_ng_run() -> None:
    # Away sides before kickoff (GA per match, oldest first; GG/NG outcomes):
    #   rd 3 A: GA 1, 0       -> no-concede streak 1   GG NG       -> NG run 1
    #   rd 3 B: GA 2, 2       -> 0                     GG GG       -> GG run 2
    #   rd 4 B: GA 2, 2, 0    -> 1                     GG GG NG    -> NG run 1
    #   rd 4 D: GA 0, 3, 1    -> 0                     NG GG GG    -> GG run 2
    #   rd 5 A: GA 1, 0, 1, 1 -> 0                     GG NG GG GG -> GG run 2
    #   rd 5 C: GA 0, 1, 2, 0 -> 1                     NG NG NG NG -> NG run 4
    # no_concede_streak >= 1 picks D v A, A v B, D v C; ng_run_min=2 picks only D v C.
    clean = Rule(min_matches_played=2, away=SideRule(no_concede_streak=StreakRange(min=1)))
    picked = [
        (d.match.home_team, d.match.away_team)
        for d in evaluate_season(WORKED_SEASON, clean)
        if d.selected
    ]
    assert picked == [("D", "A"), ("A", "B"), ("D", "C")]

    ng = Rule(min_matches_played=2, away=SideRule(ng_run_min=2))
    picked = [
        (d.match.home_team, d.match.away_team)
        for d in evaluate_season(WORKED_SEASON, ng)
        if d.selected
    ]
    assert picked == [("D", "C")]


def test_point_in_time_uses_kickoff_order_within_a_day() -> None:
    # A plays twice on day 7 (given late game first). At 20:00, A's record must include
    # the 12:30 win: GF (1 + 5) / 2 = 3.0 > 2.0 -> selected. Without it A is on 1.0.
    season = [
        m(0, "A", "B", 1, 0),
        m(0, "C", "D", 0, 0),
        m(7, "A", "C", 2, 0, kickoff=time(20)),
        m(7, "D", "A", 0, 5, kickoff=time(12, 30)),
    ]
    rule = Rule(min_matches_played=1, home=SideRule(gf_per_match_above=2.0))
    late = next(d for d in evaluate_season(season, rule) if d.match.kickoff == time(20))
    assert (late.eligible, late.selected, late.hit) == (True, True, False)


def test_a_match_never_sees_itself() -> None:
    # B's only goals come in the match being judged, so B must still be on 0.0 GF.
    season = [m(0, "B", "C", 0, 0), m(7, "A", "B", 0, 5)]
    rule = Rule(min_matches_played=1, away=SideRule(gf_per_match_above=0))
    last = evaluate_season(season, rule)[-1]
    assert not last.eligible  # A has no earlier match
    season = [m(0, "A", "C", 1, 1), *season]
    last = evaluate_season(season, rule)[-1]
    assert last.eligible
    assert not last.selected  # B's 5 goals in this match are not counted


# --- Breakdowns and validation --------------------------------------------------


def test_breakdown_by_league_and_season() -> None:
    # The same ten results again as a Bundesliga 2025-26 season: 2 selected, 1 hit each.
    other = [x.model_copy(update={"league": League.D1, "season": "2025-26"}) for x in WORKED_SEASON]
    result = run_backtest([WORKED_SEASON, other], WORKED_RULE)
    assert result.overall.selected == 4
    assert result.overall.hits == 2
    assert set(result.by_league) == {League.E0, League.D1}
    assert set(result.by_season) == {"2025-26", "2026-27"}
    assert result.by_league[League.D1].selected == 2
    assert result.by_season["2026-27"].hits == 1


def test_rule_round_trips_through_json() -> None:
    rule = Rule(
        min_matches_played=3,
        view="venue",
        home=SideRule(no_score_streak=StreakRange(min=1, max=3), ng_run_min=2),
        away=SideRule(ga_per_match_above=0.5),
    )
    assert Rule.model_validate_json(rule.model_dump_json()) == rule
    result = run_backtest([WORKED_SEASON], rule)
    assert type(result).model_validate_json(result.model_dump_json()) == result


def test_invalid_rules_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Rule(min_matches_played=0)
    with pytest.raises(ValidationError):
        StreakRange(min=3, max=1)
    with pytest.raises(ValidationError):
        Rule.model_validate({"target": "NG"})
    with pytest.raises(ValidationError):
        SideRule.model_validate({"gf_per_match_min": 1.5})  # old name: extra fields forbidden


def test_mixed_or_duplicate_league_seasons_are_rejected() -> None:
    mixed = [*WORKED_SEASON, m(40, "A", "B", 0, 0, season="2025-26")]
    with pytest.raises(ValueError, match="one league and season"):
        run_backtest([mixed], WORKED_RULE)
    with pytest.raises(ValueError, match="more than once"):
        run_backtest([WORKED_SEASON, WORKED_SEASON[:2]], WORKED_RULE)
    assert run_backtest([], WORKED_RULE).overall.eligible == 0
    assert run_backtest([[]], WORKED_RULE).overall.eligible == 0


def test_break_even_odds_are_the_inverse_hit_rate() -> None:
    s = run_backtest([WORKED_SEASON], WORKED_RULE).overall
    assert s.hit_rate is not None
    assert s.break_even_odds is not None
    assert math.isclose(s.break_even_odds * s.hit_rate, 1.0)


@pytest.mark.parametrize("n", [1, 3, 7, 50, 1000])
def test_wilson_interval_is_exact_at_the_ends(n: int) -> None:
    # Rounding once gave low = 5.6e-17 for 0 of 3, just above the rate of 0.
    assert wilson_interval(0, n).low == 0.0
    assert wilson_interval(n, n).high == 1.0
