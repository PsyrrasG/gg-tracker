"""Tests for gg_tracker_stats.models: League and Match."""

from datetime import date, time

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from gg_tracker_stats.models import League, Match

goals = st.integers(min_value=0, max_value=15)


def make_match(**overrides: object) -> Match:
    """Build a valid Match, overriding any field."""
    fields: dict[str, object] = {
        "league": League.E0,
        "season": "2024-25",
        "date": date(2024, 8, 16),
        "home_team": "Man United",
        "away_team": "Fulham",
        "home_goals": 1,
        "away_goals": 0,
    }
    fields.update(overrides)
    return Match.model_validate(fields)


# --- League -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "display_name"),
    [
        ("E0", "Premier League"),
        ("SP1", "La Liga"),
        ("I1", "Serie A"),
        ("D1", "Bundesliga"),
    ],
)
def test_league_codes_and_display_names(code: str, display_name: str) -> None:
    league = League(code)
    assert league.value == code
    assert league.display_name == display_name


def test_league_has_exactly_the_top_four() -> None:
    assert {league.value for league in League} == {"E0", "SP1", "I1", "D1"}


def test_unknown_league_code_is_rejected() -> None:
    with pytest.raises(ValueError):
        League("E1")


# --- Match: construction and validation ---------------------------------------


def test_minimal_match_has_optional_fields_unset() -> None:
    match = make_match()
    assert match.kickoff is None
    assert match.home_ht_goals is None
    assert match.away_ht_goals is None


def test_match_accepts_kickoff_and_half_time_goals() -> None:
    match = make_match(kickoff=time(20, 0), home_ht_goals=0, away_ht_goals=0)
    assert match.kickoff == time(20, 0)
    assert (match.home_ht_goals, match.away_ht_goals) == (0, 0)


def test_match_is_immutable() -> None:
    match = make_match()
    with pytest.raises(ValidationError):
        match.home_goals = 5  # type: ignore[misc]  # frozen model: asserting it fails


def test_match_is_hashable_and_equal_by_value() -> None:
    assert make_match() == make_match()
    assert len({make_match(), make_match()}) == 1


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"home_goals": -1}, id="negative-home-goals"),
        pytest.param({"away_goals": -1}, id="negative-away-goals"),
        pytest.param({"home_team": ""}, id="empty-home-team"),
        pytest.param({"away_team": "   "}, id="blank-away-team"),
        pytest.param({"away_team": "Man United"}, id="team-plays-itself"),
        pytest.param({"season": "2024/25"}, id="season-wrong-separator"),
        pytest.param({"season": "2024-26"}, id="season-not-consecutive"),
        pytest.param({"season": "24-25"}, id="season-short-year"),
        pytest.param({"home_ht_goals": 1}, id="only-one-ht-score"),
        pytest.param({"home_ht_goals": 2, "away_ht_goals": 0}, id="ht-goals-exceed-ft"),
        pytest.param({"home_ht_goals": -1, "away_ht_goals": 0}, id="negative-ht-goals"),
        pytest.param({"referee": "R Jones"}, id="unknown-field"),
    ],
)
def test_invalid_match_is_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        make_match(**overrides)


def test_season_spanning_the_century_is_valid() -> None:
    assert make_match(season="1999-00").season == "1999-00"


def test_team_names_are_stripped() -> None:
    match = make_match(home_team="  Arsenal ", away_team="Wolves\t")
    assert (match.home_team, match.away_team) == ("Arsenal", "Wolves")


def test_match_round_trips_through_json() -> None:
    match = make_match(kickoff=time(12, 30), home_ht_goals=0, away_ht_goals=0)
    assert Match.model_validate_json(match.model_dump_json()) == match


# --- Match: computed helpers --------------------------------------------------


@pytest.mark.parametrize(
    ("home", "away", "expected_gg", "expected_total"),
    [
        (1, 1, True, 2),
        (3, 2, True, 5),
        (2, 0, False, 2),
        (0, 3, False, 3),
        (0, 0, False, 0),
    ],
)
def test_is_gg_and_total_goals_examples(
    home: int, away: int, expected_gg: bool, expected_total: int
) -> None:
    match = make_match(home_goals=home, away_goals=away)
    assert match.is_gg is expected_gg
    assert match.total_goals == expected_total


@given(home=goals, away=goals)
def test_total_goals_is_sum_of_both_sides(home: int, away: int) -> None:
    match = make_match(home_goals=home, away_goals=away)
    assert match.total_goals == home + away
    assert match.total_goals >= max(home, away)


@given(home=goals, away=goals)
def test_is_gg_iff_both_teams_scored(home: int, away: int) -> None:
    match = make_match(home_goals=home, away_goals=away)
    assert match.is_gg == (home > 0 and away > 0)


@given(home=goals, away=goals)
def test_gg_implies_at_least_two_goals(home: int, away: int) -> None:
    match = make_match(home_goals=home, away_goals=away)
    if match.is_gg:
        assert match.total_goals >= 2


@given(home=goals, away=goals)
def test_helpers_are_symmetric_when_sides_swap(home: int, away: int) -> None:
    match = make_match(home_goals=home, away_goals=away)
    swapped = make_match(
        home_team=match.away_team,
        away_team=match.home_team,
        home_goals=away,
        away_goals=home,
    )
    assert swapped.is_gg == match.is_gg
    assert swapped.total_goals == match.total_goals
