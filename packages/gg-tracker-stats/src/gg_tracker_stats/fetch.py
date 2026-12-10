"""Download season CSVs from football-data.co.uk (https://www.football-data.co.uk/).

We are guests on a free service, so every request is polite: an explicit timeout, an
identifying User-Agent, conditional requests (If-Modified-Since) so unchanged files are
not re-sent, a pause between files, and a small number of retries with exponential
backoff for network errors and 5xx responses only.
"""

import os
import re
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import format_datetime, parsedate_to_datetime
from enum import StrEnum
from pathlib import Path

import httpx

from gg_tracker_stats.models import League

__all__ = [
    "BASE_URL",
    "DEFAULT_DEST_DIR",
    "MAX_RETRIES",
    "TIMEOUT_SECONDS",
    "USER_AGENT",
    "FetchResult",
    "FetchStatus",
    "fetch_season",
]

# The canonical host: www.football-data.co.uk answers every CSV with a 302 to it.
# Redirects are deliberately not followed (see _attempt).
BASE_URL = "https://football-data.co.uk/mmz4281"
USER_AGENT = "gg-tracker (+https://github.com/PsyrrasG/gg-tracker)"
TIMEOUT_SECONDS = 30.0
MAX_RETRIES = 3
BACKOFF_BASE_SECONDS = 1.0
PAUSE_BETWEEN_FILES_SECONDS = 1.0
DEFAULT_DEST_DIR = Path("data/raw")

_SEASON_CODE_RE = re.compile(r"^(\d{2})(\d{2})$")


class FetchStatus(StrEnum):
    DOWNLOADED = "downloaded"
    NOT_MODIFIED = "not modified"
    CACHED = "cached"
    """Already on disk and not requested (``missing_only``)."""
    FAILED = "failed"


@dataclass(frozen=True)
class FetchResult:
    """What happened to one league's file."""

    league: League
    status: FetchStatus
    path: Path
    error: str | None = None


class _RetryableStatusError(Exception):
    """A 5xx response: the server's problem, worth another try."""


def fetch_season(
    season: str,
    leagues: Iterable[League] = tuple(League),
    dest_dir: str | os.PathLike[str] = DEFAULT_DEST_DIR,
    *,
    client: httpx.Client | None = None,
    sleep: Callable[[float], None] = time.sleep,
    missing_only: bool = False,
) -> list[FetchResult]:
    """Download each league's CSV for one season to ``dest_dir/{season}/{code}.csv``.

    ``season`` is football-data.co.uk's four-digit code, e.g. ``"2627"`` for 2026-27.
    One league failing does not stop the others; check each result's status.

    With ``missing_only``, a file already on disk is not requested at all (status
    ``CACHED``). Use it for completed seasons, whose files no longer change.
    """
    _check_season_code(season)
    season_dir = Path(dest_dir) / season
    http = client if client is not None else httpx.Client()
    try:
        results: list[FetchResult] = []
        requested = 0
        for league in leagues:
            dest = season_dir / f"{league.value}.csv"
            if missing_only and dest.is_file():
                results.append(FetchResult(league, FetchStatus.CACHED, dest))
                continue
            if requested:
                sleep(PAUSE_BETWEEN_FILES_SECONDS)
            requested += 1
            results.append(_fetch_one(http, season, league, season_dir, sleep))
        return results
    finally:
        if client is None:
            http.close()


def _check_season_code(season: str) -> None:
    found = _SEASON_CODE_RE.fullmatch(season)
    if found is None or (int(found[1]) + 1) % 100 != int(found[2]):
        raise ValueError(f'season must be a code like "2627" (for 2026-27), got {season!r}')


def _fetch_one(
    client: httpx.Client,
    season: str,
    league: League,
    season_dir: Path,
    sleep: Callable[[float], None],
) -> FetchResult:
    url = f"{BASE_URL}/{season}/{league.value}.csv"
    dest = season_dir / f"{league.value}.csv"
    headers = {"User-Agent": USER_AGENT}
    if dest.exists():
        saved_at = datetime.fromtimestamp(dest.stat().st_mtime, UTC)
        headers["If-Modified-Since"] = format_datetime(saved_at, usegmt=True)

    last_error = ""
    for attempt in range(MAX_RETRIES + 1):
        if attempt:
            sleep(BACKOFF_BASE_SECONDS * 2 ** (attempt - 1))
        try:
            return _attempt(client, url, headers, league, dest)
        except httpx.TransportError as exc:
            last_error = f"network error: {type(exc).__name__}: {exc}"
        except _RetryableStatusError as exc:
            last_error = str(exc)
        except OSError as exc:
            return FetchResult(league, FetchStatus.FAILED, dest, f"could not save {dest}: {exc}")
    return FetchResult(
        league,
        FetchStatus.FAILED,
        dest,
        f"gave up after {MAX_RETRIES + 1} attempts; last error: {last_error}",
    )


def _attempt(
    client: httpx.Client, url: str, headers: dict[str, str], league: League, dest: Path
) -> FetchResult:
    with client.stream("GET", url, headers=headers, timeout=TIMEOUT_SECONDS) as response:
        status = response.status_code
        if status == httpx.codes.NOT_MODIFIED:
            if dest.exists():
                return FetchResult(league, FetchStatus.NOT_MODIFIED, dest)
            return FetchResult(
                league, FetchStatus.FAILED, dest, f"HTTP 304 from {url} but no local copy"
            )
        if status >= 500:
            raise _RetryableStatusError(f"HTTP {status} from {url}")
        if response.is_redirect:
            # Never follow: we only talk to the one host we were given. A redirect
            # means BASE_URL needs a deliberate update, so fail loudly with the target.
            location = response.headers.get("Location", "(no Location header)")
            return FetchResult(
                league, FetchStatus.FAILED, dest, f"HTTP {status} from {url} to {location}"
            )
        if status != httpx.codes.OK:
            return FetchResult(league, FetchStatus.FAILED, dest, f"HTTP {status} from {url}")
        _write_atomically(response, dest)
    _set_mtime_from_last_modified(dest, response.headers.get("Last-Modified"))
    return FetchResult(league, FetchStatus.DOWNLOADED, dest)


def _write_atomically(response: httpx.Response, dest: Path) -> None:
    """Stream the body to a temp file beside ``dest``, then rename it into place.

    A rename within one directory is atomic, so ``dest`` is always either the old
    file or the complete new one, never a partial download.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=".part")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as tmp:
            os.fchmod(tmp.fileno(), 0o644)  # mkstemp makes 0600; this is public data
            for chunk in response.iter_bytes():
                tmp.write(chunk)
            tmp.flush()
            os.fsync(tmp.fileno())
        tmp_path.replace(dest)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _set_mtime_from_last_modified(dest: Path, last_modified: str | None) -> None:
    """Use the server's Last-Modified as the file's mtime, so If-Modified-Since
    later compares the server's clock with itself."""
    if not last_modified:
        return
    try:
        stamp = parsedate_to_datetime(last_modified).timestamp()
    except (TypeError, ValueError):
        return
    os.utime(dest, (stamp, stamp))
