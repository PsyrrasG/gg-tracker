"""Tests for the competitions config and the committed provider team mappings."""

import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from gg_tracker_stats.fixtures.competitions import CompetitionKind, load_competitions
from gg_tracker_stats.fixtures.teams import load_team_map
from gg_tracker_stats.models import League
from gg_tracker_stats.slugs import SLUG_PATTERN

EXPECTED = Path(__file__).parent / "fixtures" / "expected" / "leagues"


def golden_teams(league: League) -> dict[str, str]:
    """name -> slug for every team in the golden fixture season."""
    data = json.loads((EXPECTED / f"{league.value}.json").read_text(encoding="utf-8"))
    return {team["team"]: team["slug"] for team in data["teams"]}


# --- competitions.json --------------------------------------------------------------


def test_committed_competitions_cover_our_four_leagues_in_order() -> None:
    competitions = load_competitions()
    assert [c.code for c in competitions] == list(League)
    assert {c.provider_code for c in competitions} == {"PL", "PD", "SA", "BL1"}
    for c in competitions:
        assert c.kind is CompetitionKind.LEAGUE
        assert c.name == c.code.display_name
        assert c.provider == "football-data.org"


def _config(*entries: dict[str, str]) -> str:
    return json.dumps({"competitions": list(entries)})


E0 = {
    "code": "E0",
    "name": "Premier League",
    "kind": "league",
    "provider": "football-data.org",
    "provider_code": "PL",
}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (_config(E0, E0), "more than once: E0"),
        (_config({**E0, "provider": "other-api"}), "provider"),
        (_config({**E0, "kind": "friendly"}), "kind"),
        (_config({**E0, "extra": "x"}), "extra"),
        (_config(), "at least 1"),
    ],
)
def test_bad_competitions_config_is_rejected(text: str, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        load_competitions(text)


# --- team_maps/football-data.org.json ----------------------------------------------


@pytest.mark.parametrize("league", list(League))
def test_every_golden_season_team_is_mapped_with_its_slug(league: League) -> None:
    mapped = {
        t.name: t.slug for t in load_team_map("football-data.org").teams if t.league is league
    }
    golden = golden_teams(league)
    assert sorted(set(golden) - set(mapped)) == [], "teams missing from the mapping"
    assert {name: mapped[name] for name in golden} == golden


def test_mapping_ids_and_slugs_are_well_formed() -> None:
    team_map = load_team_map("football-data.org")
    assert team_map.provider == "football-data.org"
    for team in team_map.teams:
        assert team.id.isdigit(), team
        assert re.fullmatch(SLUG_PATTERN, team.slug), team
        assert team_map.get(team.id) == team
    assert team_map.get("0") is None


def _mapping(*teams: dict[str, str]) -> str:
    return json.dumps({"provider": "football-data.org", "teams": list(teams)})


ARSENAL = {
    "id": "57",
    "league": "E0",
    "provider_name": "Arsenal FC",
    "name": "Arsenal",
    "slug": "arsenal",
}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (_mapping(ARSENAL, {**ARSENAL, "name": "Gunners", "slug": "gunners"}), "id 57"),
        (_mapping(ARSENAL, {**ARSENAL, "id": "1", "name": "B"}), "slug 'arsenal'"),
        (_mapping(ARSENAL, {**ARSENAL, "id": "1", "slug": "b"}), "name 'Arsenal'"),
        (_mapping({**ARSENAL, "slug": "Arsenal FC"}), "pattern"),
        (_mapping({**ARSENAL, "league": "E1"}), "league"),
    ],
)
def test_bad_team_mapping_is_rejected(text: str, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        load_team_map("football-data.org", text)


def test_same_slug_in_two_leagues_is_fine() -> None:
    text = _mapping(ARSENAL, {**ARSENAL, "id": "1", "league": "SP1"})
    assert len(load_team_map("football-data.org", text).teams) == 2
