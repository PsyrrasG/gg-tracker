"""Tests for the football-data.org provider. All HTTP goes through httpx.MockTransport,
and every response is a small synthetic body written here (no real API data)."""

import datetime as dt
import json
from collections.abc import Callable

import httpx
import pytest

from gg_tracker_stats.fetch import USER_AGENT
from gg_tracker_stats.fixtures.competitions import Competition, load_competitions
from gg_tracker_stats.fixtures.football_data_org import (
    BASE_URL,
    MIN_INTERVAL_SECONDS,
    ApiToken,
    FootballDataOrg,
)
from gg_tracker_stats.fixtures.provider import (
    FixtureStatus,
    ProviderError,
    ProviderFixture,
    ProviderTeam,
)
from gg_tracker_stats.fixtures.windows import Window, WindowKind

SECRET = "s3cr3t-token-value"
# Weekend of Fri 2026-12-18 (GMT: boundaries at 00:00Z).
WINDOW = Window(
    WindowKind.WEEKEND,
    dt.datetime(2026, 12, 18, tzinfo=dt.UTC),
    dt.datetime(2026, 12, 22, tzinfo=dt.UTC),
)
COMPETITIONS = {c.code.value: c for c in load_competitions()}
E0 = COMPETITIONS["E0"]

Handler = Callable[[httpx.Request], httpx.Response]


def team(team_id: int, name: str) -> dict[str, object]:
    return {"id": team_id, "name": name, "shortName": name, "tla": name[:3].upper()}


def match(
    status: str = "TIMED",
    utc_date: str = "2026-12-19T15:00:00Z",
    matchday: int | None = 17,
    home: tuple[int, str] = (1, "Home FC"),
    away: tuple[int, str] = (2, "Away FC"),
) -> dict[str, object]:
    return {
        "id": 1000,
        "utcDate": utc_date,
        "status": status,
        "matchday": matchday,
        "stage": "REGULAR_SEASON",
        "lastUpdated": "2026-12-17T08:00:00Z",
        "homeTeam": team(*home),
        "awayTeam": team(*away),
        "score": {"winner": None, "fullTime": {"home": None, "away": None}},
    }


def body(*matches: dict[str, object]) -> dict[str, object]:
    return {
        "filters": {"dateFrom": "2026-12-17", "dateTo": "2026-12-23"},
        "resultSet": {"count": len(matches)},
        "matches": list(matches),
    }


class Recorder:
    def __init__(self, responses: list[httpx.Response | Exception]) -> None:
        self.queue = responses
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def provider(self) -> FootballDataOrg:
        client = httpx.Client(transport=httpx.MockTransport(self.handler))
        return FootballDataOrg(client, ApiToken(SECRET), sleep=self.sleeps.append)


def ok(*matches: dict[str, object]) -> httpx.Response:
    return httpx.Response(200, json=body(*matches))


def fetch(
    responses: list[httpx.Response | Exception], competition: Competition = E0
) -> tuple[list[ProviderFixture], Recorder]:
    recorder = Recorder(responses)
    return recorder.provider().fetch(competition, WINDOW), recorder


# --- Requests -------------------------------------------------------------------------


def test_request_url_params_and_headers() -> None:
    _, rec = fetch([ok()])
    [request] = rec.requests
    assert request.method == "GET"
    assert (
        str(request.url)
        == f"{BASE_URL}/competitions/PL/matches?dateFrom=2026-12-17&dateTo=2026-12-23"
    )
    assert request.headers["X-Auth-Token"] == SECRET
    assert request.headers["User-Agent"] == USER_AGENT
    assert request.extensions["timeout"]["read"] == 30.0
    assert rec.sleeps == []


def test_summer_window_asks_for_a_day_either_side_in_utc() -> None:
    summer = Window(
        WindowKind.MIDWEEK,
        dt.datetime(2027, 6, 14, 23, tzinfo=dt.UTC),
        dt.datetime(2027, 6, 17, 23, tzinfo=dt.UTC),
    )
    rec = Recorder([ok()])
    rec.provider().fetch(COMPETITIONS["D1"], summer)
    params = rec.requests[0].url.params
    assert rec.requests[0].url.path == "/v4/competitions/BL1/matches"
    assert (params["dateFrom"], params["dateTo"]) == ("2027-06-13", "2027-06-18")


def test_the_token_is_never_in_a_url_repr_or_error() -> None:
    token = ApiToken(SECRET)
    assert SECRET not in repr(token) and SECRET not in str(token) and SECRET not in f"{token}"
    rec = Recorder([ok(), httpx.Response(403, json={"error": "The resource is restricted."})])
    provider = rec.provider()
    assert SECRET not in repr(provider.__dict__)
    provider.fetch(E0, WINDOW)
    with pytest.raises(ProviderError) as caught:
        provider.fetch(COMPETITIONS["SP1"], WINDOW)
    assert SECRET not in str(caught.value)
    assert all(SECRET not in str(r.url) for r in rec.requests)


@pytest.mark.parametrize("value", ["", "   "])
def test_an_empty_token_is_rejected(value: str) -> None:
    with pytest.raises(ValueError, match="empty"):
        ApiToken(value)


def test_requests_are_spaced_at_least_seven_seconds_apart() -> None:
    rec = Recorder([ok(), ok(), ok(), ok()])
    provider = rec.provider()
    for competition in COMPETITIONS.values():
        provider.fetch(competition, WINDOW)
    assert len(rec.requests) == 4
    assert rec.sleeps == [MIN_INTERVAL_SECONDS] * 3
    assert MIN_INTERVAL_SECONDS >= 7  # 60 / 7 < 9 requests a minute: under the 10 allowed


def test_a_429_waits_for_the_reset_header_then_retries() -> None:
    limited = httpx.Response(429, headers={"X-RequestCounter-Reset": "23"}, json={"error": "x"})
    fixtures, rec = fetch([limited, ok(match())])
    assert len(fixtures) == 1
    assert rec.sleeps == [23.0]


@pytest.mark.parametrize(
    ("header", "wait"),
    [(None, 60.0), ("soon", 60.0), ("3", MIN_INTERVAL_SECONDS), ("600", 65.0)],
)
def test_429_wait_without_a_usable_header_is_bounded(header: str | None, wait: float) -> None:
    headers = {} if header is None else {"X-RequestCounter-Reset": header}
    _, rec = fetch([httpx.Response(429, headers=headers), ok()])
    assert rec.sleeps == [wait]


def test_5xx_and_network_errors_back_off_then_succeed() -> None:
    responses: list[httpx.Response | Exception] = [
        httpx.Response(503),
        httpx.ConnectError("connection refused"),
        ok(match()),
    ]
    fixtures, rec = fetch(responses)
    assert len(fixtures) == 1
    assert len(rec.requests) == 3
    assert rec.sleeps == [MIN_INTERVAL_SECONDS, MIN_INTERVAL_SECONDS]


def test_gives_up_after_the_retries() -> None:
    with pytest.raises(ProviderError, match=r"gave up .* after 4 attempts; last error: HTTP 500"):
        fetch([httpx.Response(500)] * 4)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (
            httpx.Response(403, json={"error": "The resource you are looking for is restricted."}),
            "HTTP 403 from .*: The resource you are looking for is restricted.",
        ),
        (httpx.Response(400, json={"error": "Wrong filter."}), "HTTP 400 .*Wrong filter."),
        (httpx.Response(404, text="<html>not here</html>"), "HTTP 404 .*not here"),
        (httpx.Response(401), r"HTTP 401 .*\(empty body\)"),
        (
            httpx.Response(301, headers={"Location": "https://elsewhere.example/"}),
            "HTTP 301 .* to https://elsewhere.example/",
        ),
    ],
)
def test_client_errors_fail_at_once_with_the_message(
    response: httpx.Response, message: str
) -> None:
    rec = Recorder([response, ok()])
    with pytest.raises(ProviderError, match=message):
        rec.provider().fetch(E0, WINDOW)
    assert len(rec.requests) == 1


# --- Parsing -----------------------------------------------------------------------------


def test_statuses_are_mapped_and_matches_without_a_normal_result_dropped() -> None:
    kept = [
        match("SCHEDULED", home=(1, "A")),
        match("TIMED", home=(3, "B")),
        match("POSTPONED", home=(5, "C")),
    ]
    # Kicked off: kept as scheduled; build drops them by kick-off time against now.
    started = [
        match(status, home=(20 + i, status))
        for i, status in enumerate(
            ["IN_PLAY", "PAUSED", "EXTRA_TIME", "PENALTY_SHOOTOUT", "FINISHED"]
        )
    ]
    dropped = [
        match(status, home=(10 + i, f"X{i}"))
        for i, status in enumerate(["CANCELLED", "AWARDED", "SUSPENDED"])
    ]
    fixtures, _ = fetch([ok(*kept, *started, *dropped)])
    assert [(f.home.name, f.status, f.time_confirmed) for f in fixtures] == [
        ("A", FixtureStatus.SCHEDULED, False),
        ("B", FixtureStatus.SCHEDULED, True),
        ("C", FixtureStatus.POSTPONED, False),
        ("IN_PLAY", FixtureStatus.SCHEDULED, True),
        ("PAUSED", FixtureStatus.SCHEDULED, True),
        ("EXTRA_TIME", FixtureStatus.SCHEDULED, True),
        ("PENALTY_SHOOTOUT", FixtureStatus.SCHEDULED, True),
        ("FINISHED", FixtureStatus.SCHEDULED, True),
    ]


def test_a_fixture_in_provider_neutral_shape() -> None:
    fixtures, _ = fetch([ok(match(utc_date="2026-12-19T17:30:00+00:00", matchday=None))])
    assert fixtures == [
        ProviderFixture(
            kickoff=dt.datetime(2026, 12, 19, 17, 30, tzinfo=dt.UTC),
            status=FixtureStatus.SCHEDULED,
            time_confirmed=True,
            matchday=None,
            home=ProviderTeam(id="1", name="Home FC"),
            away=ProviderTeam(id="2", name="Away FC"),
        )
    ]
    assert fixtures[0].kickoff.tzinfo is dt.UTC


def test_unknown_status_fails_loudly() -> None:
    with pytest.raises(ProviderError, match="unknown match status 'ABANDONED'"):
        fetch([ok(match("ABANDONED"))])


@pytest.mark.parametrize(
    ("change", "where"),
    [
        (lambda m: m.pop("utcDate"), "matches.0.utcDate"),
        (lambda m: m.pop("matchday"), "matches.0.matchday"),
        (lambda m: m.update(utcDate="2026-12-19T15:00:00"), "matches.0.utcDate"),
        (lambda m: m.update(homeTeam={"name": "No id"}), "matches.0.homeTeam.id"),
    ],
)
def test_missing_or_wrong_fields_fail_loudly(
    change: Callable[[dict[str, object]], object], where: str
) -> None:
    broken = match()
    change(broken)
    with pytest.raises(ProviderError, match=f"unexpected response from .*{where}"):
        fetch([ok(broken)])


def test_a_body_that_is_not_json_fails_loudly() -> None:
    with pytest.raises(ProviderError, match="unexpected response"):
        fetch([httpx.Response(200, text="<html>maintenance</html>")])


def test_unknown_fields_are_ignored() -> None:
    extra = {**match(), "brandNewField": {"x": 1}}
    data = body(extra)
    data["somethingElse"] = []
    fixtures, _ = fetch([httpx.Response(200, content=json.dumps(data).encode())])
    assert len(fixtures) == 1


def test_a_competition_of_another_provider_is_refused() -> None:
    other = E0.model_copy(update={"provider": "elsewhere"})
    with pytest.raises(ProviderError, match=r"not a football-data\.org competition"):
        fetch([ok()], other)
