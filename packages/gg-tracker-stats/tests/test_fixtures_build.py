"""Tests for gg_tracker_stats.fixtures.build: provider results to fixtures.json."""

import datetime as dt
import json
import random
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaError

from gg_tracker_stats.export import FixturesFile, export_fixtures, render
from gg_tracker_stats.fixtures.build import TeamMappingError, build_fixtures
from gg_tracker_stats.fixtures.competitions import (
    Competition,
    CompetitionKind,
    ProviderName,
    load_competitions,
)
from gg_tracker_stats.fixtures.provider import FixtureStatus, ProviderFixture, ProviderTeam
from gg_tracker_stats.fixtures.teams import TeamMap, load_team_map
from gg_tracker_stats.fixtures.windows import Window, WindowKind
from gg_tracker_stats.models import League

UTC = dt.UTC
WINDOW = Window(
    WindowKind.WEEKEND, dt.datetime(2026, 12, 18, tzinfo=UTC), dt.datetime(2026, 12, 22, tzinfo=UTC)
)
NOW = dt.datetime(2026, 12, 19, 12, tzinfo=UTC)  # Saturday noon
COMPETITIONS = load_competitions()
TEAM_MAPS: dict[ProviderName, TeamMap] = {"football-data.org": load_team_map("football-data.org")}

# Real provider ids from the committed mapping (ids only; no API data).
ARSENAL, CHELSEA, LIVERPOOL, SPURS = "57", "61", "64", "73"
BARCELONA, REAL_MADRID = "81", "86"


def fx(
    home: str,
    away: str,
    kickoff: dt.datetime = dt.datetime(2026, 12, 19, 15, tzinfo=UTC),
    status: FixtureStatus = FixtureStatus.SCHEDULED,
    confirmed: bool = True,
    matchday: int | None = 17,
) -> ProviderFixture:
    return ProviderFixture(
        kickoff=kickoff,
        status=status,
        time_confirmed=confirmed,
        matchday=matchday,
        home=ProviderTeam(id=home, name=f"team {home}"),
        away=ProviderTeam(id=away, name=f"team {away}"),
    )


def build(
    results: dict[League, list[ProviderFixture]],
    competitions: list[Competition] = COMPETITIONS,
    now: dt.datetime = NOW,
    generated_at: dt.datetime | None = None,
) -> FixturesFile:
    full = {lg: results.get(lg, []) for lg in League}
    return build_fixtures(
        competitions=competitions,
        results=full,
        team_maps=TEAM_MAPS,
        window=WINDOW,
        now=now,
        generated_at=generated_at,
    )


def test_maps_teams_and_keeps_every_competition_in_config_order() -> None:
    out = build({League.E0: [fx(ARSENAL, CHELSEA)]})
    assert [c.code for c in out.competitions] == list(League)
    assert [len(c.fixtures) for c in out.competitions] == [1, 0, 0, 0]
    [fixture] = out.competitions[0].fixtures
    assert fixture.home.model_dump() == {"league": "E0", "slug": "arsenal", "name": "Arsenal"}
    assert fixture.away.slug == "chelsea"
    assert fixture.matchday == 17
    assert out.window.model_dump(mode="json") == {
        "kind": "weekend",
        "start": "2026-12-18T00:00:00Z",
        "end": "2026-12-22T00:00:00Z",
        "timezone": "Europe/London",
    }
    assert out.generated_at == NOW


def at(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def test_drops_kickoffs_already_past_or_outside_the_window() -> None:
    out = build(
        {
            League.E0: [
                fx(ARSENAL, CHELSEA, at(18, 20)),  # Friday: past at NOW
                fx(LIVERPOOL, SPURS, NOW),  # kicking off now: past
                fx(CHELSEA, ARSENAL, NOW + dt.timedelta(seconds=1)),
                fx(SPURS, LIVERPOOL, at(21, 23, 59)),  # Monday late: in
                fx(ARSENAL, SPURS, at(22, 0)),  # Tuesday 00:00: out
                fx(CHELSEA, LIVERPOOL, at(17, 23)),  # Thursday: out
            ]
        }
    )
    assert [(f.home.slug, f.away.slug) for f in out.competitions[0].fixtures] == [
        ("chelsea", "arsenal"),
        ("tottenham", "liverpool"),
    ]


def test_a_backdated_now_keeps_the_whole_window_but_generated_at_stays_real() -> None:
    # As at the window's start, Friday night's match (finished by NOW) was still to come.
    start = WINDOW.start
    out = build(
        {League.E0: [fx(ARSENAL, CHELSEA, at(18, 20)), fx(LIVERPOOL, SPURS, start)]},
        now=start,
        generated_at=NOW,
    )
    assert [(f.home.slug, f.away.slug) for f in out.competitions[0].fixtures] == [
        ("arsenal", "chelsea")
    ]
    assert out.generated_at == NOW


def test_generated_at_must_be_aware() -> None:
    with pytest.raises(ValueError, match="generated_at must be timezone-aware"):
        build({}, generated_at=dt.datetime(2026, 12, 19, 12))


def test_postponed_and_provisional_fixtures_are_kept_with_their_status() -> None:
    out = build(
        {
            League.E0: [
                fx(ARSENAL, CHELSEA, status=FixtureStatus.POSTPONED, confirmed=False),
                fx(LIVERPOOL, SPURS, confirmed=False, matchday=None),
            ]
        }
    )
    got = [
        (f.home.slug, f.status, f.time_confirmed, f.matchday) for f in out.competitions[0].fixtures
    ]
    assert got == [
        ("arsenal", FixtureStatus.POSTPONED, False, 17),
        ("liverpool", FixtureStatus.SCHEDULED, False, None),
    ]


def test_sorted_by_kickoff_then_slugs_and_deterministic() -> None:
    three = dt.datetime(2026, 12, 20, 15, tzinfo=UTC)
    items = [
        fx(SPURS, ARSENAL, three),
        fx(LIVERPOOL, CHELSEA, three),
        fx(ARSENAL, LIVERPOOL, three - dt.timedelta(hours=2)),
        fx(CHELSEA, SPURS, three),
    ]
    first = render(build({League.E0: items}))
    for seed in range(5):
        shuffled = items[:]
        random.Random(seed).shuffle(shuffled)
        assert render(build({League.E0: shuffled})) == first
    out = build({League.E0: items})
    assert [f.home.slug for f in out.competitions[0].fixtures] == [
        "arsenal",
        "chelsea",
        "liverpool",
        "tottenham",
    ]


def test_every_unmapped_team_is_listed_in_one_error() -> None:
    with pytest.raises(TeamMappingError) as caught:
        build(
            {
                League.E0: [fx(ARSENAL, "999001"), fx("999002", CHELSEA)],
                League.SP1: [fx(BARCELONA, "999003"), fx("999003", REAL_MADRID)],
            }
        )
    message = str(caught.value)
    assert message.startswith("3 team(s) in the window need a mapping update")
    assert "team_maps/football-data.org.json" in message
    for line in (
        "E0 (football-data.org): team id 999001: 'team 999001' is not mapped",
        "E0 (football-data.org): team id 999002: 'team 999002' is not mapped",
        "SP1 (football-data.org): team id 999003: 'team 999003' is not mapped",
    ):
        assert line in message


def test_unmapped_teams_outside_the_window_are_ignored() -> None:
    past = dt.datetime(2026, 12, 18, 20, tzinfo=UTC)
    out = build({League.E0: [fx(ARSENAL, "999001", past), fx(ARSENAL, CHELSEA)]})
    assert len(out.competitions[0].fixtures) == 1


def test_a_team_mapped_to_another_league_fails_in_a_league() -> None:
    with pytest.raises(TeamMappingError, match="'team 81' is mapped to SP1, not this league"):
        build({League.E0: [fx(ARSENAL, BARCELONA)]})


def test_a_cup_may_mix_leagues() -> None:
    cup = COMPETITIONS[0].model_copy(update={"kind": CompetitionKind.CUP, "name": "A Cup"})
    out = build({League.E0: [fx(ARSENAL, BARCELONA)]}, competitions=[cup])
    [fixture] = out.competitions[0].fixtures
    assert (fixture.home.league, fixture.away.league) == (League.E0, League.SP1)


def test_inputs_are_checked() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        build({}, now=dt.datetime(2026, 12, 19, 12))
    with pytest.raises(ValueError, match="no provider results for E0"):
        build_fixtures(
            competitions=COMPETITIONS, results={}, team_maps=TEAM_MAPS, window=WINDOW, now=NOW
        )


# --- The written file --------------------------------------------------------------------

SCHEMAS = Path(__file__).resolve().parents[3] / "schemas"


def test_written_file_validates_and_has_the_agreed_layout(tmp_path: Path) -> None:
    out = build(
        {
            League.E0: [fx(ARSENAL, CHELSEA, status=FixtureStatus.POSTPONED, confirmed=False)],
            League.SP1: [fx(BARCELONA, REAL_MADRID, matchday=None)],
        }
    )
    path = export_fixtures(out, tmp_path)
    assert path == tmp_path / "fixtures.json"
    raw = path.read_bytes()
    assert raw.endswith(b"}\n") and b"\r" not in raw
    data = json.loads(raw)
    schema = json.loads((SCHEMAS / "fixtures.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(data)
    assert list(data) == ["schema_version", "generated_at", "source", "window", "competitions"]
    assert data["schema_version"] == 1
    assert data["generated_at"] == "2026-12-19T12:00:00Z"
    assert data["source"]["name"] == "football-data.org"
    assert "BeGambleAware" in data["source"]["note"]
    assert "due" not in data["source"]["note"].lower()
    first = data["competitions"][0]
    assert list(first) == ["code", "name", "kind", "fixtures"]
    assert first["fixtures"] == [
        {
            "kickoff": "2026-12-19T15:00:00Z",
            "status": "postponed",
            "time_confirmed": False,
            "matchday": 17,
            "home": {"league": "E0", "slug": "arsenal", "name": "Arsenal"},
            "away": {"league": "E0", "slug": "chelsea", "name": "Chelsea"},
        }
    ]
    assert FixturesFile.model_validate_json(raw) == out


def test_schema_rejects_a_different_version_and_bad_slugs() -> None:
    data = json.loads(render(build({League.E0: [fx(ARSENAL, CHELSEA)]})))
    validator = Draft202012Validator(
        json.loads((SCHEMAS / "fixtures.schema.json").read_text(encoding="utf-8"))
    )
    with pytest.raises(SchemaError):
        validator.validate({**data, "schema_version": 2})
    data["competitions"][0]["fixtures"][0]["home"]["slug"] = "Not A Slug"
    with pytest.raises(SchemaError):
        validator.validate(data)
