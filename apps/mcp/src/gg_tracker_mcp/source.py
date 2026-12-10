"""Where the server reads its data from (ADR-0011).

The default is the published site. The only override is the environment variable
GG_TRACKER_DATA_URL, for development and tests, and it may only point at this machine:
http(s)://localhost or http(s)://127.0.0.1 (any port and path), a file:// URL, or a local
directory. Tool arguments never choose the source.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from urllib.parse import unquote, urlsplit

__all__ = [
    "DEFAULT_DATA_URL",
    "ENV_VAR",
    "LOCAL_HOSTS",
    "DataSource",
    "DirSource",
    "HttpSource",
    "SourceError",
    "resolve_source",
]

DEFAULT_DATA_URL: Final = "https://psyrrasg.github.io/gg-tracker/data/"
ENV_VAR: Final = "GG_TRACKER_DATA_URL"
LOCAL_HOSTS: Final = frozenset({"localhost", "127.0.0.1"})


class SourceError(ValueError):
    """GG_TRACKER_DATA_URL is not an allowed data source; the message says why."""


@dataclass(frozen=True)
class HttpSource:
    """JSON files under an http(s) base URL that ends with a slash."""

    base_url: str

    def describe(self) -> str:
        return self.base_url


@dataclass(frozen=True)
class DirSource:
    """JSON files in a local directory, laid out like the data branch."""

    root: Path

    def describe(self) -> str:
        return str(self.root)


DataSource = HttpSource | DirSource


def resolve_source(env: Mapping[str, str] | None = None) -> DataSource:
    """The data source from the environment: the published site unless overridden."""
    value = (os.environ if env is None else env).get(ENV_VAR, "").strip()
    if not value:
        return HttpSource(DEFAULT_DATA_URL)
    parts = urlsplit(value)
    if parts.scheme in ("http", "https"):
        if parts.hostname not in LOCAL_HOSTS or parts.username or parts.password:
            raise SourceError(
                f"{ENV_VAR} may only point at http://localhost or http://127.0.0.1 "
                f"(or a local directory), not {value!r}. Unset it to use the published site."
            )
        if parts.query or parts.fragment:
            raise SourceError(f"{ENV_VAR} must not have a query or fragment: {value!r}")
        base = value if value.endswith("/") else f"{value}/"
        return HttpSource(base)
    if parts.scheme == "file":
        if parts.netloc not in ("", "localhost"):
            raise SourceError(f"{ENV_VAR}: a file:// URL must be on this machine: {value!r}")
        return _dir_source(Path(unquote(parts.path)), value)
    if parts.scheme == "":
        return _dir_source(Path(value).expanduser(), value)
    raise SourceError(
        f"{ENV_VAR} must be an http://localhost or http://127.0.0.1 URL, a file:// URL or a "
        f"local directory, not {value!r}."
    )


def _dir_source(path: Path, value: str) -> DirSource:
    root = path.resolve()
    if not root.is_dir():
        raise SourceError(f"{ENV_VAR} points at {value!r}, which is not a directory.")
    return DirSource(root)
