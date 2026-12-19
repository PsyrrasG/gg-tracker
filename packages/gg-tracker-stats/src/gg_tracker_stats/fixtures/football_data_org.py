"""football-data.org v4 as a fixture provider (https://www.football-data.org/, ADR-0015).

One request per competition: ``GET /v4/competitions/{code}/matches`` with ``dateFrom``
and ``dateTo``. The docs disagree on whether ``dateTo`` is inclusive, so we ask for a day
more on each side of the window and let ``build`` clip to the window by kick-off time.

We are guests on a free tier (10 requests a minute), so every request is polite, as in
``gg_tracker_stats.fetch``: an explicit timeout, our User-Agent, no redirects followed, at
least ``MIN_INTERVAL_SECONDS`` between requests (so never more than about 8.6 a minute,
retries included), the server's reset time honoured on a 429, and backoff on network
errors and 5xx responses.

The API token is read from ``FOOTBALL_DATA_ORG_TOKEN`` by the caller and wrapped in
``ApiToken``. It is sent only in the ``X-Auth-Token`` header: never in a URL, an error
message, a log line or a repr, and never written to disk.
"""

import datetime as dt
import time
from collections.abc import Callable
from typing import Final

import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError
from pydantic.alias_generators import to_camel

from gg_tracker_stats.fetch import BACKOFF_BASE_SECONDS, MAX_RETRIES, TIMEOUT_SECONDS, USER_AGENT
from gg_tracker_stats.fixtures.competitions import Competition, ProviderName
from gg_tracker_stats.fixtures.provider import (
    FixtureStatus,
    ProviderError,
    ProviderFixture,
    ProviderTeam,
)
from gg_tracker_stats.fixtures.windows import Window

__all__ = [
    "BASE_URL",
    "MIN_INTERVAL_SECONDS",
    "PROVIDER_NAME",
    "TOKEN_ENV",
    "ApiToken",
    "FootballDataOrg",
]

PROVIDER_NAME: Final[ProviderName] = "football-data.org"
BASE_URL: Final = "https://api.football-data.org/v4"
TOKEN_ENV: Final = "FOOTBALL_DATA_ORG_TOKEN"
MIN_INTERVAL_SECONDS: Final = 7.0
RATE_LIMIT_FALLBACK_SECONDS: Final = 60.0
"""How long to wait after a 429 that has no usable X-RequestCounter-Reset header."""
RATE_LIMIT_MAX_WAIT_SECONDS: Final = 65.0
"""The free tier's counter resets every minute; never wait much longer than that."""

# Statuses from the v4 lookup tables. Kept: (our status, kick-off time confirmed).
_KEEP: Final[dict[str, tuple[FixtureStatus, bool]]] = {
    "SCHEDULED": (FixtureStatus.SCHEDULED, False),  # a rough date, no exact time yet
    "TIMED": (FixtureStatus.SCHEDULED, True),  # exact date and time set
    "POSTPONED": (FixtureStatus.POSTPONED, False),  # listed at its original date
    # Kicked off already. Kept as scheduled: build drops every match that kicked off at
    # or before ``now``, so these only survive a backdated ``--now`` (a window
    # republished from its start), when, as of ``now``, they were still to be played.
    "IN_PLAY": (FixtureStatus.SCHEDULED, True),
    "PAUSED": (FixtureStatus.SCHEDULED, True),
    "EXTRA_TIME": (FixtureStatus.SCHEDULED, True),
    "PENALTY_SHOOTOUT": (FixtureStatus.SCHEDULED, True),
    "FINISHED": (FixtureStatus.SCHEDULED, True),
}
_DROP: Final = frozenset(
    {
        "CANCELLED",  # won't be played
        "AWARDED",  # result given without a match
        "SUSPENDED",  # stopped and not finished: no normal result to wait for
    }
)


class ApiToken:
    """A secret that can't leak through repr(), str() or an f-string."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        value = value.strip()
        if not value:
            raise ValueError("the API token is empty")
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "ApiToken(***)"

    __str__ = __repr__


# --- Response models (only the fields we use; anything else is ignored) ---------------


class _Api(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", alias_generator=to_camel)


class _Team(_Api):
    id: int
    name: str


class _Match(_Api):
    utc_date: AwareDatetime
    status: str
    matchday: int | None  # the key must be there; null is allowed
    home_team: _Team
    away_team: _Team


class _Matches(_Api):
    matches: list[_Match]


# --- The provider ------------------------------------------------------------------------


class FootballDataOrg:
    """football-data.org v4. One instance spaces out all of its requests."""

    def __init__(
        self,
        client: httpx.Client,
        token: ApiToken,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client
        self._token = token
        self._sleep = sleep
        self._requests = 0

    @property
    def name(self) -> ProviderName:
        return PROVIDER_NAME

    def fetch(self, competition: Competition, window: Window) -> list[ProviderFixture]:
        if competition.provider != PROVIDER_NAME:
            raise ProviderError(f"{competition.code.value} is not a {PROVIDER_NAME} competition")
        url = f"{BASE_URL}/competitions/{competition.provider_code}/matches"
        params = {
            "dateFrom": (window.start - dt.timedelta(days=1)).date().isoformat(),
            "dateTo": (window.end + dt.timedelta(days=1)).date().isoformat(),
        }
        where = str(httpx.URL(url, params=params))
        matches = _parse(self._get(url, params, where), where)
        fixtures: list[ProviderFixture] = []
        for match in matches.matches:
            fixture = _to_fixture(match, where)
            if fixture is not None:
                fixtures.append(fixture)
        return fixtures

    def _get(self, url: str, params: dict[str, str], where: str) -> bytes:
        last_error = ""
        wait = 0.0
        for attempt in range(MAX_RETRIES + 1):
            self._pause(wait)
            try:
                response = self._client.get(
                    url,
                    params=params,
                    headers={"X-Auth-Token": self._token.reveal(), "User-Agent": USER_AGENT},
                    timeout=TIMEOUT_SECONDS,
                    follow_redirects=False,
                )
            except httpx.TransportError as exc:
                last_error = f"network error: {type(exc).__name__}: {exc}"
                wait = BACKOFF_BASE_SECONDS * 2**attempt
                continue
            status = response.status_code
            if status == httpx.codes.OK:
                return response.content
            if status == httpx.codes.TOO_MANY_REQUESTS:
                last_error = "HTTP 429: rate limit reached"
                wait = _rate_limit_wait(response.headers.get("X-RequestCounter-Reset"))
                continue
            if status >= 500:
                last_error = f"HTTP {status}"
                wait = BACKOFF_BASE_SECONDS * 2**attempt
                continue
            if response.is_redirect:
                location = response.headers.get("Location", "(no Location header)")
                raise ProviderError(f"HTTP {status} from {where} to {location}")
            raise ProviderError(f"HTTP {status} from {where}: {_error_text(response)}")
        raise ProviderError(
            f"gave up on {where} after {MAX_RETRIES + 1} attempts; last error: {last_error}"
        )

    def _pause(self, wait: float) -> None:
        """Keep at least MIN_INTERVAL_SECONDS between requests, or wait longer if asked."""
        if self._requests:
            self._sleep(max(MIN_INTERVAL_SECONDS, wait))
        self._requests += 1


def _rate_limit_wait(header: str | None) -> float:
    try:
        seconds = float(header) if header is not None else RATE_LIMIT_FALLBACK_SECONDS
    except ValueError:
        seconds = RATE_LIMIT_FALLBACK_SECONDS
    return min(max(seconds, 1.0), RATE_LIMIT_MAX_WAIT_SECONDS)


def _error_text(response: httpx.Response) -> str:
    """The API's {"error": "..."} message, or the start of the body."""
    try:
        body: object = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict) and isinstance(body.get("error"), str):
        return str(body["error"])
    return response.text[:200].strip() or "(empty body)"


def _parse(content: bytes, where: str) -> _Matches:
    try:
        return _Matches.model_validate_json(content)
    except ValidationError as exc:
        reasons = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or '(body)'}: {err['msg']}"
            for err in exc.errors()[:5]
        )
        more = f" (and {exc.error_count() - 5} more)" if exc.error_count() > 5 else ""
        raise ProviderError(f"unexpected response from {where}: {reasons}{more}") from None


def _to_fixture(match: _Match, where: str) -> ProviderFixture | None:
    if match.status in _DROP:
        return None
    kept = _KEEP.get(match.status)
    if kept is None:
        raise ProviderError(
            f"unknown match status {match.status!r} from {where}; "
            "decide how to treat it in football_data_org.py"
        )
    status, time_confirmed = kept
    return ProviderFixture(
        kickoff=match.utc_date.astimezone(dt.UTC),
        status=status,
        time_confirmed=time_confirmed,
        matchday=match.matchday,
        home=ProviderTeam(id=str(match.home_team.id), name=match.home_team.name),
        away=ProviderTeam(id=str(match.away_team.id), name=match.away_team.name),
    )
