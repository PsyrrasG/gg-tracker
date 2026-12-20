"""Tests for gg_tracker_stats.export: the site's JSON files and their schemas."""

import json
import random
from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import cast

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaError

from gg_tracker_stats.export import (
    SCHEMA_VERSION,
    IndexFile,
    LeagueFile,
    export_site,
    schema_documents,
    write_schemas,
)
from gg_tracker_stats.loader import load_matches
from gg_tracker_stats.models import League, Match

TESTS = Path(__file__).parent
SNAPSHOT = TESTS / "fixtures" / "snapshot_2026-12-03"
EXPECTED = TESTS / "fixtures" / "expected"
SCHEMAS = Path(__file__).resolve().parents[3] / "schemas"
GENERATED_AT = datetime(2026, 12, 8, tzinfo=UTC)
SEASON = "2026-27"
REGENERATE = "uv run gg-tracker schemas"

FILES = [
    "index.json",
    *(f"leagues/{league.value}.json" for league in League),
    *(f"matches/{league.value}.json" for league in League),
]
SCHEMA_FOR = (
    {"index.json": "index.schema.json"}
    | {f"leagues/{league.value}.json": "league.schema.json" for league in League}
    | {f"matches/{league.value}.json": "matches.schema.json" for league in League}
)

JsonObject = dict[str, object]


@pytest.fixture(scope="module")
def snapshot() -> dict[League, list[Match]]:
    return {lg: load_matches(SNAPSHOT / f"{lg.value}.csv", lg, SEASON) for lg in League}


@pytest.fixture(scope="module")
def exported(snapshot: dict[League, list[Match]], tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("site")
    export_site(snapshot, SEASON, out, GENERATED_AT)
    return out


def load_json(path: Path) -> JsonObject:
    return cast(JsonObject, json.loads(path.read_text(encoding="utf-8")))


def m(day: int, home: str, away: str, hg: int, ag: int, league: League = League.E0) -> Match:
    return Match(
        league=league,
        season=SEASON,
        date=date(2026, 8, 1) + timedelta(days=day),
        home_team=home,
        away_team=away,
        home_goals=hg,
        away_goals=ag,
    )


# --- Golden files ---------------------------------------------------------------


@pytest.mark.parametrize("name", FILES)
def test_export_matches_golden_file_byte_for_byte(exported: Path, name: str) -> None:
    actual = (exported / name).read_bytes()
    expected = (EXPECTED / name).read_bytes()
    if actual != expected:
        got, want = actual.decode().splitlines(), expected.decode().splitlines()
        first = next(
            (i for i, (a, b) in enumerate(zip(got, want, strict=False)) if a != b),
            min(len(got), len(want)),
        )
        pytest.fail(
            f"{name} differs from the golden file at line {first + 1}:\n"
            f"  got:  {got[first] if first < len(got) else '<end of file>'}\n"
            f"  want: {want[first] if first < len(want) else '<end of file>'}"
        )


def test_export_writes_exactly_the_expected_files(
    snapshot: dict[League, list[Match]], tmp_path: Path
) -> None:
    written = export_site(snapshot, SEASON, tmp_path, GENERATED_AT)
    assert sorted(p.relative_to(tmp_path).as_posix() for p in written) == sorted(FILES)
    on_disk = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.json"))
    assert on_disk == sorted(FILES)


# --- Schemas --------------------------------------------------------------------


@pytest.mark.parametrize("name", FILES)
def test_every_exported_file_validates_against_its_schema(exported: Path, name: str) -> None:
    schema = load_json(SCHEMAS / SCHEMA_FOR[name])
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(load_json(exported / name))


def test_schema_rejects_a_different_version_or_a_missing_field(exported: Path) -> None:
    validator = Draft202012Validator(load_json(SCHEMAS / "league.schema.json"))
    data = load_json(exported / "leagues/E0.json")
    with pytest.raises(SchemaError):
        validator.validate({**data, "schema_version": SCHEMA_VERSION + 1})
    with pytest.raises(SchemaError):
        validator.validate({k: v for k, v in data.items() if k != "overview"})
    with pytest.raises(SchemaError):
        validator.validate({**data, "surprise": True})


def test_committed_schemas_match_the_models() -> None:
    documents = schema_documents()
    assert sorted(documents) == [
        "findings.schema.json",
        "fixtures.schema.json",
        "index.schema.json",
        "league.schema.json",
        "matches.schema.json",
    ]
    for name, text in documents.items():
        committed = (SCHEMAS / name).read_text(encoding="utf-8")
        assert committed == text, f"schemas/{name} is out of date; run `{REGENERATE}`"


def test_write_schemas_writes_the_documents(tmp_path: Path) -> None:
    write_schemas(tmp_path)
    for name, text in schema_documents().items():
        assert (tmp_path / name).read_bytes() == text.encode("utf-8")


def test_schema_documents_identify_themselves() -> None:
    for name, text in schema_documents().items():
        schema = json.loads(text)
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert schema["$id"].endswith(f"/schemas/{name}")
        assert text.endswith("}\n")


# --- Determinism ----------------------------------------------------------------


def test_exporting_twice_gives_identical_bytes(
    snapshot: dict[League, list[Match]], tmp_path: Path
) -> None:
    export_site(snapshot, SEASON, tmp_path / "a", GENERATED_AT)
    shuffled = {lg: random.Random(7).sample(ms, len(ms)) for lg, ms in reversed(snapshot.items())}
    export_site(shuffled, SEASON, tmp_path / "b", GENERATED_AT)
    for name in FILES:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


# --- Contract details on a small league -----------------------------------------


def small_league(tmp_path: Path) -> tuple[JsonObject, JsonObject, str]:
    matches = [
        m(0, "Bravo", "Alpha", 1, 0),
        m(7, "Alpha", "Çorum", 0, 0),
        m(14, "Çorum", "Alpha", 0, 0),
    ]
    export_site({League.E0: matches}, SEASON, tmp_path, GENERATED_AT)
    text = (tmp_path / "leagues/E0.json").read_text(encoding="utf-8")
    return load_json(tmp_path / "index.json"), json.loads(text), text


def test_index_contents(tmp_path: Path) -> None:
    index, _, _ = small_league(tmp_path)
    assert list(index) == ["schema_version", "season", "generated_at", "source", "leagues"]
    assert index["schema_version"] == 1
    assert index["generated_at"] == "2026-12-08T00:00:00Z"
    source = cast(JsonObject, index["source"])
    assert source["name"] == "football-data.co.uk"
    assert source["url"] == "https://www.football-data.co.uk/"
    assert "BeGambleAware" in cast(str, source["note"])
    assert index["leagues"] == [
        {
            "code": "E0",
            "name": "Premier League",
            "matches": 3,
            "last_date": "2026-08-15",
            "file": "leagues/E0.json",
            "matches_file": "matches/E0.json",
        }
    ]


def test_league_file_layout_and_full_precision(tmp_path: Path) -> None:
    _, league, text = small_league(tmp_path)
    assert list(league) == [
        "schema_version",
        "league",
        "season",
        "overview",
        "gg_by_matchday",
        "teams",
    ]
    assert league["league"] == {"code": "E0", "name": "Premier League"}
    teams = cast(list[JsonObject], league["teams"])
    assert [t["team"] for t in teams] == ["Alpha", "Bravo", "Çorum"]
    alpha_all = cast(JsonObject, teams[0]["all"])
    assert alpha_all["goals_against_per_match"] == 1 / 3
    assert '"goals_against_per_match": 0.3333333333333333' in text
    assert '"goals_per_match": 0.3333333333333333' in text
    assert list(teams[0]) == ["team", "slug", "all", "home", "away", "last_match"]
    assert [t["slug"] for t in teams] == ["alpha", "bravo", "corum"]


def test_new_venue_fields_are_optional_but_always_exported(tmp_path: Path) -> None:
    """Optional in the contract (older files lack them), never null in what we write."""
    _, league, _ = small_league(tmp_path)
    new = {"wins", "draws", "losses", "points", "goal_difference"}
    schema = load_json(SCHEMAS / "league.schema.json")
    venue_schema = cast(dict[str, JsonObject], schema["$defs"])["VenueStats"]
    assert not new & set(cast(list[str], venue_schema["required"]))
    for team in cast(list[JsonObject], league["teams"]):
        for view in ("all", "home", "away"):
            figures = cast(JsonObject, team[view])
            assert all(isinstance(figures[field], int) for field in new)


def test_text_format(tmp_path: Path) -> None:
    _, _, text = small_league(tmp_path)
    raw = (tmp_path / "leagues/E0.json").read_bytes()
    assert raw.endswith(b"}\n")
    assert not raw.endswith(b"\n\n")
    assert b"\r" not in raw
    assert "Çorum".encode() in raw  # UTF-8, not \u escapes
    assert text.startswith('{\n  "schema_version": 1,')


def test_files_parse_back_through_their_models(exported: Path) -> None:
    index = IndexFile.model_validate_json((exported / "index.json").read_bytes())
    assert [lg.code for lg in index.leagues] == [lg.value for lg in League]
    for lg in index.leagues:
        league = LeagueFile.model_validate_json((exported / lg.file).read_bytes())
        assert league.league.code == lg.code
        assert league.overview.matches == lg.matches


def test_generated_at_is_normalised_to_utc(tmp_path: Path) -> None:
    athens = timezone(timedelta(hours=2))
    export_site(
        {League.E0: [m(0, "A", "B", 1, 0)]},
        SEASON,
        tmp_path,
        datetime(2026, 12, 8, 2, tzinfo=athens),
    )
    assert load_json(tmp_path / "index.json")["generated_at"] == "2026-12-08T00:00:00Z"


def test_invalid_input_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="timezone"):
        export_site({League.E0: [m(0, "A", "B", 1, 0)]}, SEASON, tmp_path, datetime(2026, 12, 8))
    with pytest.raises(ValueError, match="no matches"):
        export_site({League.E0: []}, SEASON, tmp_path, GENERATED_AT)
    with pytest.raises(ValueError, match="D1 matches given for E0"):
        export_site({League.E0: [m(0, "A", "B", 1, 0, League.D1)]}, SEASON, tmp_path, GENERATED_AT)
    with pytest.raises(ValueError, match="season 2025-26"):
        export_site({League.E0: [m(0, "A", "B", 1, 0)]}, "2025-26", tmp_path, GENERATED_AT)
    with pytest.raises(ValueError, match="at least one league"):
        export_site({}, SEASON, tmp_path, GENERATED_AT)


def test_schema_type_names_are_the_agreed_contract_names() -> None:
    # These names become the generated TypeScript types; renaming one is a contract change.
    index = json.loads(schema_documents()["index.schema.json"])
    league = json.loads(schema_documents()["league.schema.json"])
    assert index["title"] == "IndexFile"
    assert sorted(index["$defs"]) == ["League", "LeagueIndexEntry", "Source"]
    assert league["title"] == "LeagueFile"
    assert sorted(league["$defs"]) == [
        "LastMatch",
        "League",
        "LeagueOverview",
        "LeagueRef",
        "MatchdayStats",
        "Outcome",
        "Run",
        "RunRecord",
        "TeamStats",
        "Venue",
        "VenueStats",
    ]
    fixtures = json.loads(schema_documents()["fixtures.schema.json"])
    assert fixtures["title"] == "FixturesFile"
    assert sorted(fixtures["$defs"]) == [
        "CompetitionKind",
        "Fixture",
        "FixtureCompetition",
        "FixtureStatus",
        "FixtureTeam",
        "FixtureWindow",
        "FixturesSource",
        "League",
        "WindowKind",
    ]


# --- matches/{code}.json ----------------------------------------------------------------


def test_matches_file_lists_every_match_in_order_with_matchdays(tmp_path: Path) -> None:
    matches = [
        Match(
            league=League.E0,
            season=SEASON,
            date=date(2026, 8, 8),
            kickoff=time(17, 30),
            home_team="Nott'm Forest",
            away_team="Alpha",
            home_goals=2,
            away_goals=1,
        ),
        Match(
            league=League.E0,
            season=SEASON,
            date=date(2026, 8, 8),
            kickoff=time(12, 30),
            home_team="Bravo",
            away_team="Çorum",
            home_goals=0,
            away_goals=0,
        ),
        m(14, "Alpha", "Bravo", 1, 1),
    ]
    export_site({League.E0: matches}, SEASON, tmp_path, GENERATED_AT)
    data = load_json(tmp_path / "matches/E0.json")
    assert list(data) == ["schema_version", "league", "season", "matches"]
    assert data["league"] == {"code": "E0", "name": "Premier League"}
    rows = cast(list[JsonObject], data["matches"])
    assert rows == [
        {
            "date": "2026-08-08",
            "kickoff": "12:30",
            "matchday": 1,
            "home": {"slug": "bravo", "name": "Bravo"},
            "away": {"slug": "corum", "name": "Çorum"},
            "home_goals": 0,
            "away_goals": 0,
            "is_gg": False,
        },
        {
            "date": "2026-08-08",
            "kickoff": "17:30",
            "matchday": 1,
            "home": {"slug": "nottm-forest", "name": "Nott'm Forest"},
            "away": {"slug": "alpha", "name": "Alpha"},
            "home_goals": 2,
            "away_goals": 1,
            "is_gg": True,
        },
        {
            "date": "2026-08-15",
            "kickoff": None,
            "matchday": 2,
            "home": {"slug": "alpha", "name": "Alpha"},
            "away": {"slug": "bravo", "name": "Bravo"},
            "home_goals": 1,
            "away_goals": 1,
            "is_gg": True,
        },
    ]
    league = load_json(tmp_path / "leagues/E0.json")
    slugs = {t["team"]: t["slug"] for t in cast(list[JsonObject], league["teams"])}
    assert slugs["Nott'm Forest"] == "nottm-forest"


def test_golden_matches_agree_with_the_league_files() -> None:
    """Every team's last 5 and played count in leagues/ follow from matches/."""
    for league in League:
        teams = cast(
            list[JsonObject], load_json(EXPECTED / f"leagues/{league.value}.json")["teams"]
        )
        rows = cast(
            list[JsonObject], load_json(EXPECTED / f"matches/{league.value}.json")["matches"]
        )
        for team in teams:
            mine = [
                r
                for r in rows
                if team["slug"]
                in (cast(JsonObject, r["home"])["slug"], cast(JsonObject, r["away"])["slug"])
            ]
            stats = cast(JsonObject, team["all"])
            assert len(mine) == stats["matches"], team["team"]
            last5 = ["GG" if r["is_gg"] else "NG" for r in reversed(mine)][:5]
            assert last5 == stats["last5"], team["team"]
