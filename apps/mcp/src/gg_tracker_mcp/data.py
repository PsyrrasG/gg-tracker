"""Read gg-tracker's published JSON: fetch, check, parse and cache (ADR-0011).

Files are parsed with the exporter's own models from gg_tracker_stats.export, so the types
are never duplicated. The exporter keeps them strict; this reader is tolerant: unknown
fields are ignored (ADR-0005, amendment 2), so an additive change to the published data
never breaks an installed server. A different schema_version is refused with a clear
message instead.

Paths are fixed by this module (index.json, leagues/{code}.json, matches/{code}.json,
findings.json) from the League enum, never taken from tool input or from the data.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Final

import httpx
from pydantic import BaseModel, ValidationError

from gg_tracker_mcp.source import DataSource, DirSource, HttpSource
from gg_tracker_stats.export import (
    SCHEMA_VERSION,
    FindingsFile,
    IndexFile,
    LeagueFile,
    MatchesFile,
)
from gg_tracker_stats.models import League

__all__ = [
    "CACHE_TTL_SECONDS",
    "MAX_FILE_BYTES",
    "USER_AGENT",
    "DataError",
    "DataStore",
    "parse_tolerant",
]

CACHE_TTL_SECONDS: Final = 300.0
"""How long a fetched file is reused. The data changes at most three times a week."""

MAX_FILE_BYTES: Final = 20_000_000
"""Refuse anything bigger: the largest real file (findings.json) is well under 1 MB."""

USER_AGENT: Final = "gg-tracker-mcp (+https://github.com/PsyrrasG/gg-tracker)"
TIMEOUT: Final = httpx.Timeout(10.0, connect=5.0)


class DataError(Exception):
    """The data can't be read. The message is written for the person using the tool."""


def parse_tolerant[M: BaseModel](model: type[M], data: object) -> M:
    """Validate with the exporter's model, ignoring fields it doesn't know (at any depth)."""
    return model.model_validate(data, extra="ignore")


class DataStore:
    """Read-only access to the published files, cached in memory for a short time."""

    def __init__(
        self,
        source: DataSource,
        *,
        ttl: float = CACHE_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.source = source
        self._ttl = ttl
        self._clock = clock
        self._transport = transport
        self._cache: dict[str, tuple[float, BaseModel]] = {}

    async def index(self) -> IndexFile:
        return await self._get("index.json", IndexFile)

    async def league(self, league: League) -> LeagueFile:
        return await self._get(f"leagues/{League(league).value}.json", LeagueFile)

    async def matches(self, league: League) -> MatchesFile:
        return await self._get(f"matches/{League(league).value}.json", MatchesFile)

    async def findings(self) -> FindingsFile:
        return await self._get("findings.json", FindingsFile)

    async def _get[M: BaseModel](self, path: str, model: type[M]) -> M:
        now = self._clock()
        hit = self._cache.get(path)
        if hit is not None and hit[0] > now and isinstance(hit[1], model):
            return hit[1]
        raw = await self._read(path)
        parsed = self._parse(path, raw, model)
        self._cache[path] = (now + self._ttl, parsed)
        return parsed

    async def _read(self, path: str) -> bytes:
        if isinstance(self.source, DirSource):
            return _read_file(self.source.root, path)
        return await self._fetch(self.source, path)

    async def _fetch(self, source: HttpSource, path: str) -> bytes:
        url = source.base_url + path
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT,
                follow_redirects=False,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                transport=self._transport,
            ) as client:
                response = await client.get(url)
        except httpx.TimeoutException as exc:
            raise DataError(
                f"The gg-tracker data site ({source.base_url}) took too long to answer. "
                "Try again in a minute."
            ) from exc
        except httpx.TransportError as exc:
            raise DataError(
                f"Couldn't reach the gg-tracker data site ({source.base_url}). Check the "
                "connection and try again in a minute."
            ) from exc
        if response.status_code == 404:
            raise DataError(_not_published(path))
        if response.status_code != 200:
            raise DataError(
                f"The gg-tracker data site answered {response.status_code} for {path}. "
                "It may be updating; try again in a minute."
            )
        if len(response.content) > MAX_FILE_BYTES:
            raise DataError(f"{path} is unexpectedly large; refusing to read it.")
        return response.content

    def _parse[M: BaseModel](self, path: str, raw: bytes, model: type[M]) -> M:
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise DataError(f"{path} isn't valid JSON. Try again in a minute.") from exc
        version = data.get("schema_version") if isinstance(data, dict) else None
        if version != SCHEMA_VERSION:
            raise DataError(
                f"{path} has schema_version {version!r}, but this server reads version "
                f"{SCHEMA_VERSION}. Update gg-tracker-mcp to read the latest data."
            )
        try:
            return parse_tolerant(model, data)
        except ValidationError as exc:
            raise DataError(
                f"{path} doesn't match the gg-tracker data format ({exc.error_count()} "
                "problems). Try again later; if it persists, please open an issue."
            ) from exc


def _read_file(root: Path, path: str) -> bytes:
    file = (root / path).resolve()
    if not file.is_relative_to(root):
        raise DataError(f"{path} is outside the data directory.")
    try:
        if file.stat().st_size > MAX_FILE_BYTES:
            raise DataError(f"{path} is unexpectedly large; refusing to read it.")
        return file.read_bytes()
    except FileNotFoundError as exc:
        raise DataError(_not_published(path)) from exc
    except OSError as exc:
        raise DataError(f"Couldn't read {path} from {root}: {exc.strerror}.") from exc


def _not_published(path: str) -> str:
    if path == "findings.json":
        return (
            "The findings haven't been published yet. They appear after the next "
            "scheduled data update."
        )
    return f"{path} isn't published yet. It appears after the next scheduled data update."
