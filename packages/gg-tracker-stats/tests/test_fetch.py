"""Tests for gg_tracker_stats.fetch. All HTTP goes through httpx.MockTransport."""

import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from email.utils import format_datetime
from pathlib import Path

import httpx
import pytest

from gg_tracker_stats.fetch import (
    BASE_URL,
    TIMEOUT_SECONDS,
    USER_AGENT,
    FetchResult,
    FetchStatus,
    fetch_season,
)
from gg_tracker_stats.models import League

CSV = b"Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG\r\nE0,16/08/2026,20:00,A,B,1,0\r\n"
OLD_CSV = b"Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\r\n"
SAVED_AT = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)

Handler = Callable[[httpx.Request], httpx.Response]


class Recorder:
    """Collects requests and sleeps so tests can assert on them."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


class BrokenStream(httpx.SyncByteStream):
    """A body that sends some bytes, then the connection drops."""

    def __iter__(self) -> Iterator[bytes]:
        yield b"Div,Date,HomeTeam\r\nE0,16/08/2026,"
        raise httpx.ReadError("connection reset by peer")


def run(
    tmp_path: Path,
    responses: list[httpx.Response | Exception] | Handler,
    leagues: tuple[League, ...] = (League.E0,),
) -> tuple[list[FetchResult], Recorder]:
    """Run fetch_season against a scripted sequence of responses (or a handler)."""
    recorder = Recorder()
    queue = list(responses) if isinstance(responses, list) else None

    def handler(request: httpx.Request) -> httpx.Response:
        recorder.requests.append(request)
        if queue is None:
            assert callable(responses)
            return responses(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results = fetch_season("2627", leagues, tmp_path, client=client, sleep=recorder.sleep)
    return results, recorder


def saved(tmp_path: Path, code: str = "E0") -> Path:
    return tmp_path / "2627" / f"{code}.csv"


def make_existing(tmp_path: Path, code: str = "E0") -> Path:
    path = saved(tmp_path, code)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(OLD_CSV)
    stamp = SAVED_AT.timestamp()
    os.utime(path, (stamp, stamp))
    return path


def leftovers(tmp_path: Path) -> list[str]:
    """Every file under tmp_path other than the final CSVs (i.e. temp files)."""
    return sorted(
        p.name for p in tmp_path.rglob("*") if p.is_file() and not p.name.endswith(".csv")
    )


# --- 200: fresh download ------------------------------------------------------


def test_downloads_new_file(tmp_path: Path) -> None:
    results, recorder = run(tmp_path, [httpx.Response(200, content=CSV)])

    assert results == [FetchResult(League.E0, FetchStatus.DOWNLOADED, saved(tmp_path))]
    assert saved(tmp_path).read_bytes() == CSV
    assert leftovers(tmp_path) == []
    assert recorder.sleeps == []


def test_request_is_polite_and_well_formed(tmp_path: Path) -> None:
    _, recorder = run(tmp_path, [httpx.Response(200, content=CSV)])

    [request] = recorder.requests
    assert str(request.url) == f"{BASE_URL}/2627/E0.csv"
    # The canonical host: www.football-data.co.uk answers with a 302 to it.
    assert str(request.url) == "https://football-data.co.uk/mmz4281/2627/E0.csv"
    assert request.headers["User-Agent"] == USER_AGENT
    assert USER_AGENT == "gg-tracker (+https://github.com/PsyrrasG/gg-tracker)"
    assert "If-Modified-Since" not in request.headers
    assert request.extensions["timeout"] == dict.fromkeys(
        ("connect", "read", "write", "pool"), TIMEOUT_SECONDS
    )
    assert TIMEOUT_SECONDS == 30.0


def test_last_modified_header_becomes_file_mtime(tmp_path: Path) -> None:
    last_modified = datetime(2026, 12, 3, 22, 15, tzinfo=UTC)
    response = httpx.Response(
        200, content=CSV, headers={"Last-Modified": format_datetime(last_modified, usegmt=True)}
    )
    run(tmp_path, [response])

    assert saved(tmp_path).stat().st_mtime == last_modified.timestamp()


def test_200_replaces_existing_file(tmp_path: Path) -> None:
    make_existing(tmp_path)
    results, _ = run(tmp_path, [httpx.Response(200, content=CSV)])

    assert results[0].status is FetchStatus.DOWNLOADED
    assert saved(tmp_path).read_bytes() == CSV


# --- 304: conditional requests ------------------------------------------------


def test_existing_file_sends_if_modified_since_from_mtime(tmp_path: Path) -> None:
    make_existing(tmp_path)
    _, recorder = run(tmp_path, [httpx.Response(304)])

    assert recorder.requests[0].headers["If-Modified-Since"] == "Tue, 01 Dec 2026 09:30:00 GMT"


def test_304_keeps_existing_file(tmp_path: Path) -> None:
    make_existing(tmp_path)
    results, _ = run(tmp_path, [httpx.Response(304)])

    assert results == [FetchResult(League.E0, FetchStatus.NOT_MODIFIED, saved(tmp_path))]
    assert saved(tmp_path).read_bytes() == OLD_CSV
    assert saved(tmp_path).stat().st_mtime == SAVED_AT.timestamp()


def test_304_without_a_local_file_fails(tmp_path: Path) -> None:
    results, _ = run(tmp_path, [httpx.Response(304)])

    assert results[0].status is FetchStatus.FAILED
    assert not saved(tmp_path).exists()


# --- Retries: network errors and 5xx only -------------------------------------


def test_retries_5xx_then_succeeds_with_exponential_backoff(tmp_path: Path) -> None:
    results, recorder = run(
        tmp_path,
        [httpx.Response(503), httpx.Response(502), httpx.Response(200, content=CSV)],
    )

    assert results[0].status is FetchStatus.DOWNLOADED
    assert len(recorder.requests) == 3
    assert recorder.sleeps == [1.0, 2.0]


def test_retries_network_error_then_succeeds(tmp_path: Path) -> None:
    results, recorder = run(
        tmp_path,
        [httpx.ConnectError("connection refused"), httpx.Response(200, content=CSV)],
    )

    assert results[0].status is FetchStatus.DOWNLOADED
    assert len(recorder.requests) == 2
    assert recorder.sleeps == [1.0]


def test_timeout_is_retried(tmp_path: Path) -> None:
    results, recorder = run(
        tmp_path,
        [httpx.ReadTimeout("timed out"), httpx.Response(200, content=CSV)],
    )

    assert results[0].status is FetchStatus.DOWNLOADED
    assert len(recorder.requests) == 2


def test_gives_up_after_three_retries(tmp_path: Path) -> None:
    results, recorder = run(tmp_path, lambda request: httpx.Response(500))

    [result] = results
    assert result.status is FetchStatus.FAILED
    assert result.error is not None
    assert "500" in result.error
    assert len(recorder.requests) == 4  # 1 attempt + 3 retries
    assert recorder.sleeps == [1.0, 2.0, 4.0]
    assert not saved(tmp_path).exists()


@pytest.mark.parametrize("status", [400, 403, 404, 410, 429])
def test_4xx_fails_without_retrying(tmp_path: Path, status: int) -> None:
    results, recorder = run(tmp_path, lambda request: httpx.Response(status))

    [result] = results
    assert result.status is FetchStatus.FAILED
    assert result.error is not None
    assert str(status) in result.error
    assert len(recorder.requests) == 1
    assert recorder.sleeps == []
    assert not saved(tmp_path).exists()


# --- Atomic writes ------------------------------------------------------------


def test_broken_download_leaves_no_partial_file(tmp_path: Path) -> None:
    results, recorder = run(tmp_path, lambda request: httpx.Response(200, stream=BrokenStream()))

    assert results[0].status is FetchStatus.FAILED
    assert len(recorder.requests) == 4  # a dropped connection is a network error
    assert not saved(tmp_path).exists()
    assert leftovers(tmp_path) == []


def test_broken_download_keeps_previous_file_intact(tmp_path: Path) -> None:
    make_existing(tmp_path)
    results, _ = run(tmp_path, lambda request: httpx.Response(200, stream=BrokenStream()))

    assert results[0].status is FetchStatus.FAILED
    assert saved(tmp_path).read_bytes() == OLD_CSV
    assert leftovers(tmp_path) == []


def test_broken_download_then_retry_succeeds(tmp_path: Path) -> None:
    results, _ = run(
        tmp_path,
        [httpx.Response(200, stream=BrokenStream()), httpx.Response(200, content=CSV)],
    )

    assert results[0].status is FetchStatus.DOWNLOADED
    assert saved(tmp_path).read_bytes() == CSV
    assert leftovers(tmp_path) == []


# --- Several leagues ----------------------------------------------------------


def test_fetches_every_league_by_default_in_order(tmp_path: Path) -> None:
    recorder = Recorder()

    def handler(request: httpx.Request) -> httpx.Response:
        recorder.requests.append(request)
        return httpx.Response(200, content=CSV)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results = fetch_season("2627", dest_dir=tmp_path, client=client, sleep=recorder.sleep)

    assert [r.league for r in results] == [League.E0, League.SP1, League.I1, League.D1]
    assert [r.path for r in results] == [saved(tmp_path, code) for code in League]
    assert all(r.status is FetchStatus.DOWNLOADED for r in results)


def test_pauses_between_leagues(tmp_path: Path) -> None:
    _, recorder = run(
        tmp_path, lambda request: httpx.Response(200, content=CSV), leagues=tuple(League)
    )

    assert recorder.sleeps == [1.0, 1.0, 1.0]


def test_one_failed_league_does_not_stop_the_others(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/SP1.csv"):
            return httpx.Response(404)
        return httpx.Response(200, content=CSV)

    results, _ = run(tmp_path, handler, leagues=(League.E0, League.SP1, League.I1))

    assert [r.status for r in results] == [
        FetchStatus.DOWNLOADED,
        FetchStatus.FAILED,
        FetchStatus.DOWNLOADED,
    ]
    assert not saved(tmp_path, "SP1").exists()


# --- Input validation ---------------------------------------------------------


@pytest.mark.parametrize("season", ["2026-27", "26/27", "2628", "262", "abcd"])
def test_invalid_season_code_is_rejected(tmp_path: Path, season: str) -> None:
    with pytest.raises(ValueError, match="season"):
        fetch_season(season, dest_dir=tmp_path)


def test_century_season_code_is_accepted(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=CSV)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        [result] = fetch_season("9900", (League.E0,), tmp_path, client=client, sleep=lambda s: None)

    assert result.path == tmp_path / "9900" / "E0.csv"


# --- Edges --------------------------------------------------------------------


def test_local_write_error_fails_without_retrying(tmp_path: Path) -> None:
    (tmp_path / "2627").write_text("a file where the season folder should be")
    results, recorder = run(tmp_path, lambda request: httpx.Response(200, content=CSV))

    [result] = results
    assert result.status is FetchStatus.FAILED
    assert result.error is not None
    assert "could not save" in result.error
    assert len(recorder.requests) == 1


def test_unparseable_last_modified_is_ignored(tmp_path: Path) -> None:
    response = httpx.Response(200, content=CSV, headers={"Last-Modified": "not a date"})
    results, _ = run(tmp_path, [response])

    assert results[0].status is FetchStatus.DOWNLOADED
    assert saved(tmp_path).read_bytes() == CSV


def test_own_client_is_created_and_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[httpx.Client] = []
    real_client = httpx.Client

    def make_client() -> httpx.Client:
        client = real_client(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, content=CSV))
        )
        created.append(client)
        return client

    monkeypatch.setattr(httpx, "Client", make_client)
    [result] = fetch_season("2627", (League.E0,), tmp_path, sleep=lambda s: None)

    assert result.status is FetchStatus.DOWNLOADED
    assert [c.is_closed for c in created] == [True]


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_redirect_is_not_followed_and_names_the_target(tmp_path: Path, status: int) -> None:
    target = "https://elsewhere.example/E0.csv"
    results, recorder = run(
        tmp_path, lambda request: httpx.Response(status, headers={"Location": target})
    )

    [result] = results
    assert result.status is FetchStatus.FAILED
    assert result.error is not None
    assert str(status) in result.error
    assert target in result.error
    assert len(recorder.requests) == 1


def test_saved_file_has_normal_permissions(tmp_path: Path) -> None:
    run(tmp_path, [httpx.Response(200, content=CSV)])

    # mkstemp creates 0600 temp files; the final CSV is public data, so 0644.
    assert saved(tmp_path).stat().st_mode & 0o777 == 0o644


def test_missing_only_does_not_request_cached_files(tmp_path: Path) -> None:
    saved(tmp_path).parent.mkdir(parents=True)
    saved(tmp_path).write_bytes(OLD_CSV)
    recorder = Recorder()

    def handler(request: httpx.Request) -> httpx.Response:
        recorder.requests.append(request)
        return httpx.Response(200, content=CSV)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results = fetch_season(
            "2627",
            (League.E0, League.D1),
            tmp_path,
            client=client,
            sleep=recorder.sleep,
            missing_only=True,
        )
    assert [r.status for r in results] == [FetchStatus.CACHED, FetchStatus.DOWNLOADED]
    assert [r.url.path for r in recorder.requests] == ["/mmz4281/2627/D1.csv"]
    assert saved(tmp_path).read_bytes() == OLD_CSV
    assert recorder.sleeps == []  # no pause before the first real request
