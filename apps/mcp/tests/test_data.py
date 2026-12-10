import json
import time
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from gg_tracker_mcp.data import USER_AGENT, DataError, DataStore, parse_tolerant
from gg_tracker_mcp.source import DirSource, HttpSource
from gg_tracker_stats.export import IndexFile, LeagueFile
from gg_tracker_stats.models import League

from .mcp_golden import obj, raw

pytestmark = pytest.mark.anyio

BASE = "http://127.0.0.1:4173/gg-tracker/data/"


def http_store(
    transport: httpx.MockTransport,
    *,
    ttl: float = 300.0,
    clock: Callable[[], float] = time.monotonic,
) -> DataStore:
    return DataStore(HttpSource(BASE), transport=transport, ttl=ttl, clock=clock)


async def test_reads_every_golden_file(store: DataStore) -> None:
    index = await store.index()
    assert [e.code for e in index.leagues] == [League.E0, League.SP1, League.I1, League.D1]
    for league in League:
        assert (await store.league(league)).league.code == league
        assert (await store.matches(league)).matches
    assert len((await store.findings()).seasons) == 16


# --- tolerant reader (ADR-0005 amendment 2, ADR-0011) -----------------------------------


def with_unknown_fields() -> dict[str, object]:
    """The E0 league file with unknown fields added at the top and three levels down."""
    data = raw("leagues/E0.json")
    data["added_later"] = {"anything": [1, 2]}
    obj(data["league"])["country"] = "England"
    teams = data["teams"]
    assert isinstance(teams, list)
    first = obj(teams[0])
    first["new_flag"] = True
    obj(first["all"])["xg_per_match"] = 1.7
    obj(obj(data["overview"])["gg_runs"])["median"] = 2
    return data


def test_extra_unknown_fields_still_parse() -> None:
    parsed = parse_tolerant(LeagueFile, with_unknown_fields())
    assert parsed.teams[0].team == "Arsenal"
    assert parsed.model_dump() == LeagueFile.model_validate(raw("leagues/E0.json")).model_dump()


def test_the_exporter_models_stay_strict() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        LeagueFile.model_validate(with_unknown_fields())


async def test_store_ignores_unknown_fields_in_files(tmp_path: Path) -> None:
    (tmp_path / "leagues").mkdir()
    (tmp_path / "leagues/E0.json").write_text(json.dumps(with_unknown_fields()))
    league = await DataStore(DirSource(tmp_path)).league(League.E0)
    assert league.league.name == "Premier League"


async def test_still_rejects_missing_or_wrong_fields(tmp_path: Path) -> None:
    data = raw("index.json")
    del data["season"]
    (tmp_path / "index.json").write_text(json.dumps(data))
    with pytest.raises(DataError, match="doesn't match the gg-tracker data format"):
        await DataStore(DirSource(tmp_path)).index()


@pytest.mark.parametrize("version", [2, 0, None, "1"])
async def test_refuses_another_schema_version(tmp_path: Path, version: object) -> None:
    data = raw("index.json")
    data["schema_version"] = version
    (tmp_path / "index.json").write_text(json.dumps(data))
    with pytest.raises(DataError, match="Update gg-tracker-mcp"):
        await DataStore(DirSource(tmp_path)).index()


async def test_missing_findings_say_not_published_yet(tmp_path: Path) -> None:
    with pytest.raises(DataError, match="haven't been published yet"):
        await DataStore(DirSource(tmp_path)).findings()


async def test_invalid_json(tmp_path: Path) -> None:
    (tmp_path / "index.json").write_text("{not json")
    with pytest.raises(DataError, match="isn't valid JSON"):
        await DataStore(DirSource(tmp_path)).index()


# --- http ----------------------------------------------------------------------------


def serve_golden(seen: list[httpx.Request]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        relative = request.url.path.removeprefix("/gg-tracker/data/")
        return httpx.Response(200, json=raw(relative))

    return httpx.MockTransport(handler)


async def test_fetches_fixed_paths_with_a_user_agent() -> None:
    seen: list[httpx.Request] = []
    store = http_store(serve_golden(seen))
    await store.league(League.SP1)
    assert str(seen[0].url) == f"{BASE}leagues/SP1.json"
    assert seen[0].headers["User-Agent"] == USER_AGENT


async def test_caches_for_the_ttl_then_refetches() -> None:
    seen: list[httpx.Request] = []
    now = [1000.0]
    store = http_store(serve_golden(seen), ttl=300.0, clock=lambda: now[0])
    first = await store.index()
    now[0] += 299
    assert await store.index() is first
    assert len(seen) == 1
    now[0] += 2
    await store.index()
    assert len(seen) == 2


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(500), "answered 500"),
        (httpx.Response(404), "isn't published yet"),
        (httpx.Response(302, headers={"Location": "https://evil.example/"}), "answered 302"),
    ],
)
async def test_http_errors_are_friendly(response: httpx.Response, message: str) -> None:
    store = http_store(httpx.MockTransport(lambda _: response))
    with pytest.raises(DataError, match=message):
        await store.index()


@pytest.mark.parametrize(
    ("exc", "message"),
    [
        (httpx.ConnectError("refused"), "Couldn't reach the gg-tracker data site"),
        (httpx.ReadTimeout("slow"), "took too long"),
    ],
)
async def test_unreachable_site_is_friendly(exc: Exception, message: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc

    with pytest.raises(DataError, match=message):
        await http_store(httpx.MockTransport(handler)).index()


def test_index_model_is_the_exporters() -> None:
    assert parse_tolerant(IndexFile, raw("index.json")).season == "2026-27"
