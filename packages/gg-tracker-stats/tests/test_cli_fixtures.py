"""Tests for `gg-tracker fixtures`, end to end. No network: football-data.org is replaced
by httpx.MockTransport serving small synthetic bodies (team ids from our committed
mapping; no real API data). The output is compared with a golden file."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from gg_tracker_stats import cli
from gg_tracker_stats.fixtures.football_data_org import MIN_INTERVAL_SECONDS, TOKEN_ENV

GOLDEN = Path(__file__).parent / "fixtures" / "expected_fixtures" / "fixtures.json"
SECRET = "test-token-not-real"
NOW = "2026-12-19T12:00:00Z"  # Saturday noon: the weekend of Fri 18 to Mon 21 December

runner = CliRunner()

Bodies = dict[str, list[dict[str, object]]]


def m(
    utc_date: str,
    status: str,
    home: tuple[int, str],
    away: tuple[int, str],
    matchday: int | None = 17,
) -> dict[str, object]:
    return {
        "id": 1,
        "utcDate": utc_date,
        "status": status,
        "matchday": matchday,
        "stage": "REGULAR_SEASON",
        "homeTeam": {"id": home[0], "name": home[1]},
        "awayTeam": {"id": away[0], "name": away[1]},
    }


# Synthetic fixtures for the weekend of 18 to 21 December 2026, keyed by provider code.
BODIES: Bodies = {
    "PL": [
        m("2026-12-18T20:00:00Z", "FINISHED", (57, "Arsenal FC"), (61, "Chelsea FC")),
        m("2026-12-19T11:30:00Z", "IN_PLAY", (1076, "Coventry City FC"), (322, "Hull City AFC")),
        m("2026-12-19T15:00:00Z", "TIMED", (64, "Liverpool FC"), (73, "Tottenham Hotspur FC")),
        m("2026-12-19T12:30:00Z", "TIMED", (65, "Manchester City FC"), (66, "Manchester Utd")),
        m("2026-12-20T14:00:00Z", "SCHEDULED", (351, "Nottingham Forest FC"), (397, "Brighton")),
        m("2026-12-21T20:00:00Z", "POSTPONED", (62, "Everton FC"), (63, "Fulham FC")),
        m("2026-12-22T19:30:00Z", "TIMED", (341, "Leeds United FC"), (71, "Sunderland AFC")),
    ],
    "PD": [
        m("2026-12-19T20:00:00Z", "TIMED", (81, "FC Barcelona"), (86, "Real Madrid CF"), 16),
        m("2026-12-20T17:00:00Z", "CANCELLED", (82, "Getafe CF"), (285, "Elche CF"), 16),
        m("2026-12-21T20:00:00Z", "TIMED", (5335, "Racing"), (560, "Deportivo"), 16),
    ],
    "SA": [],
    "BL1": [
        m("2026-12-18T19:30:00Z", "FINISHED", (4, "Borussia Dortmund"), (5, "FC Bayern")),
        m("2026-12-19T14:30:00Z", "TIMED", (18, "Borussia M'gladbach"), (1, "1. FC Köln"), None),
    ],
}


class Api:
    """A fake football-data.org: records requests, serves BODIES (or a fixed response)."""

    def __init__(self, bodies: Bodies = BODIES, response: httpx.Response | None = None) -> None:
        self.bodies = bodies
        self.response = response
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.response is not None:
            return self.response
        code = request.url.path.split("/")[3]
        return httpx.Response(200, json={"filters": {}, "matches": self.bodies[code]})


@pytest.fixture(autouse=True)
def seams(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    sleeps: list[float] = []
    monkeypatch.setattr(cli, "_sleep", sleeps.append)
    monkeypatch.setattr(cli, "_now", lambda: datetime(2026, 12, 19, 12, tzinfo=UTC))
    monkeypatch.setenv(TOKEN_ENV, SECRET)
    return sleeps


def serve(monkeypatch: pytest.MonkeyPatch, api: Api) -> Api:
    monkeypatch.setattr(
        cli, "_http_client", lambda: httpx.Client(transport=httpx.MockTransport(api.handler))
    )
    return api


def run(*args: str) -> tuple[int, str]:
    result = runner.invoke(cli.app, ["fixtures", *args])
    return result.exit_code, result.output


def test_fixtures_match_the_golden_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, seams: list[float]
) -> None:
    api = serve(monkeypatch, Api())
    code, output = run("--now", NOW, "--out", str(tmp_path))
    assert code == 0, output
    assert (tmp_path / "fixtures.json").read_bytes() == GOLDEN.read_bytes()
    assert [r.url.path for r in api.requests] == [
        f"/v4/competitions/{c}/matches" for c in ("PL", "PD", "SA", "BL1")
    ]
    assert all(r.headers["X-Auth-Token"] == SECRET for r in api.requests)
    assert all(SECRET not in str(r.url) for r in api.requests)
    assert seams == [MIN_INTERVAL_SECONDS] * 3
    assert output.splitlines() == [
        "Window: weekend, Fri 18 Dec 2026 00:00 until Tue 22 Dec 00:00 (Europe/London)",
        "E0 Premier League: 4 fixtures",
        "SP1 La Liga: 2 fixtures",
        "I1 Serie A: 0 fixtures",
        "D1 Bundesliga: 1 fixture",
        f"Wrote {tmp_path / 'fixtures.json'}",
        "Fixtures from football-data.org, for information only. Not betting advice.",
    ]
    assert SECRET not in output


def test_the_clock_is_used_without_now(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    serve(monkeypatch, Api())
    code, _ = run("--out", str(tmp_path))
    assert code == 0
    assert (tmp_path / "fixtures.json").read_bytes() == GOLDEN.read_bytes()


def test_a_backdated_now_republishes_the_whole_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    serve(monkeypatch, Api())
    code, output = run("--now", "2026-12-18T00:00:00Z", "--out", str(tmp_path))
    assert code == 0, output
    assert "E0 Premier League: 6 fixtures" in output
    assert "D1 Bundesliga: 2 fixtures" in output
    data = json.loads((tmp_path / "fixtures.json").read_text(encoding="utf-8"))
    assert data["generated_at"] == "2026-12-19T12:00:00Z"  # the clock, not --now
    assert data["window"]["start"] == "2026-12-18T00:00:00Z"
    e0 = data["competitions"][0]["fixtures"]
    assert [(f["home"]["slug"], f["status"]) for f in e0[:2]] == [
        ("arsenal", "scheduled"),  # FINISHED today, still to come at --now
        ("coventry", "scheduled"),  # IN_PLAY today
    ]
    d1 = data["competitions"][3]["fixtures"]
    assert d1[0]["home"]["slug"] == "dortmund"


def test_window_override_asks_for_the_next_midweek(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    api = serve(monkeypatch, Api())
    code, output = run("--now", NOW, "--window", "midweek", "--out", str(tmp_path))
    assert code == 0, output
    assert "Window: midweek, Tue 22 Dec 2026 00:00 until Fri 25 Dec 00:00" in output
    params = api.requests[0].url.params
    assert (params["dateFrom"], params["dateTo"]) == ("2026-12-21", "2026-12-26")
    data = json.loads((tmp_path / "fixtures.json").read_text(encoding="utf-8"))
    assert data["window"]["kind"] == "midweek"
    [leeds] = data["competitions"][0]["fixtures"]
    assert leeds["home"]["slug"] == "leeds"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_token_is_a_clear_error_before_any_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv(TOKEN_ENV)
    else:
        monkeypatch.setenv(TOKEN_ENV, value)
    api = serve(monkeypatch, Api())
    code, output = run("--now", NOW, "--out", str(tmp_path))
    assert code == 1
    assert f"Error: {TOKEN_ENV} is not set" in output
    assert api.requests == []
    assert not (tmp_path / "fixtures.json").exists()


def plain(output: str) -> str:
    """Typer's error box without colour codes, borders or line wrapping.

    Rich colours the box when it thinks it has a terminal (as on CI), and wraps it at
    the console width, so compare words, not raw text."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", output)
    return " ".join(re.sub(r"[│╭╮╰╯─]", " ", text).split())


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("2026-12-19T12:00:00", "has no time zone"),
        ("2026-12-19", "has no time zone"),
        ("Saturday", "is not an ISO 8601 date-time"),
    ],
)
def test_now_must_be_an_aware_iso_datetime(tmp_path: Path, value: str, reason: str) -> None:
    code, output = run("--now", value, "--out", str(tmp_path))
    assert code == 2
    text = plain(output)
    assert "--now" in text
    assert f"'{value}' {reason}" in text
    assert not (tmp_path / "fixtures.json").exists()


def test_unmapped_teams_fail_listing_each_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bodies = {
        **BODIES,
        "SA": [m("2026-12-20T14:00:00Z", "TIMED", (990001, "Promoted FC"), (100, "AS Roma"))],
        "BL1": [m("2026-12-20T14:30:00Z", "TIMED", (990002, "Aufsteiger"), (990003, "Neu 04"))],
    }
    serve(monkeypatch, Api(bodies))
    code, output = run("--now", NOW, "--out", str(tmp_path))
    assert code == 1
    assert "3 team(s) in the window need a mapping update" in output
    for team_id in ("990001", "990002", "990003"):
        assert f"team id {team_id}" in output
    assert not (tmp_path / "fixtures.json").exists()


def test_api_errors_fail_without_leaking_the_token(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    serve(monkeypatch, Api(response=httpx.Response(403, json={"error": "Restricted."})))
    code, output = run("--now", NOW, "--out", str(tmp_path))
    assert code == 1
    assert "HTTP 403" in output and "Restricted." in output
    assert SECRET not in output
    assert not (tmp_path / "fixtures.json").exists()


def test_tracebacks_never_show_local_variables() -> None:
    assert cli.app.pretty_exceptions_show_locals is False
