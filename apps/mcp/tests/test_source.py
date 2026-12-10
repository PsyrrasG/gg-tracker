from pathlib import Path

import pytest

from gg_tracker_mcp.source import (
    DEFAULT_DATA_URL,
    ENV_VAR,
    DirSource,
    HttpSource,
    SourceError,
    resolve_source,
)


def test_default_is_the_published_site() -> None:
    assert resolve_source({}) == HttpSource("https://psyrrasg.github.io/gg-tracker/data/")
    assert resolve_source({ENV_VAR: "  "}) == HttpSource(DEFAULT_DATA_URL)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("http://localhost:4173/gg-tracker/data/", "http://localhost:4173/gg-tracker/data/"),
        ("http://127.0.0.1:5173/gg-tracker/data", "http://127.0.0.1:5173/gg-tracker/data/"),
        ("https://localhost/data/", "https://localhost/data/"),
        ("http://LOCALHOST:8000", "http://LOCALHOST:8000/"),
    ],
)
def test_allows_local_http(value: str, expected: str) -> None:
    assert resolve_source({ENV_VAR: value}) == HttpSource(expected)


@pytest.mark.parametrize(
    "value",
    [
        "https://psyrrasg.github.io/gg-tracker/data/",
        "https://example.com/data/",
        "http://localhost.example.com/data/",
        "http://127.0.0.1.nip.io/data/",
        "http://user:pw@localhost/data/",
        "http://192.168.1.10/data/",
        "http://[::1]/data/",
        "http://localhost/data/?x=1",
        "ftp://localhost/data/",
        "javascript:alert(1)",
        "file://otherhost/srv/data",
    ],
)
def test_refuses_anything_else(value: str) -> None:
    with pytest.raises(SourceError, match=ENV_VAR):
        resolve_source({ENV_VAR: value})


def test_allows_a_local_directory_as_path_or_file_url(tmp_path: Path) -> None:
    assert resolve_source({ENV_VAR: str(tmp_path)}) == DirSource(tmp_path.resolve())
    assert resolve_source({ENV_VAR: tmp_path.as_uri()}) == DirSource(tmp_path.resolve())


def test_refuses_a_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="not a directory"):
        resolve_source({ENV_VAR: str(tmp_path / "nope")})
