"""smoke_release.py with a fake `uv` (no network, no installs)."""

from __future__ import annotations

import re
import subprocess
import tomllib
from collections.abc import Sequence
from pathlib import Path

import pytest

from smoke_release import SmokeError, lock_problems, main, project_toml, smoke

PYPI = 'source = { registry = "https://pypi.org/simple" }'
TEST = 'source = { registry = "https://test.pypi.org/simple/" }'


def lock(*packages: tuple[str, str]) -> str:
    body = (
        '[[package]]\nname = "gg-tracker-release-smoke"\nversion = "0"\n'
        'source = { virtual = "." }\n'
    )
    for name, source in packages:
        body += f'\n[[package]]\nname = "{name}"\nversion = "1"\n{source}\n'
    return "version = 1\n\n" + body


# --- the throwaway project ---------------------------------------------------------------


def test_testpypi_project_pins_only_our_packages_to_an_explicit_index() -> None:
    data = tomllib.loads(project_toml("gg-tracker-mcp", "0.1.0", "testpypi"))
    assert data["project"]["dependencies"] == ["gg-tracker-mcp==0.1.0", "gg-tracker-stats"]
    (index,) = data["tool"]["uv"]["index"]
    assert index == {"name": "testpypi", "url": "https://test.pypi.org/simple/", "explicit": True}
    assert data["tool"]["uv"]["sources"] == {
        "gg-tracker-mcp": {"index": "testpypi"},
        "gg-tracker-stats": {"index": "testpypi"},
    }
    assert "index-strategy" not in data["tool"]["uv"]


def test_stats_project_pins_only_stats() -> None:
    data = tomllib.loads(project_toml("gg-tracker-stats", "0.1.0", "testpypi"))
    assert data["project"]["dependencies"] == ["gg-tracker-stats==0.1.0"]
    assert data["tool"]["uv"]["sources"] == {"gg-tracker-stats": {"index": "testpypi"}}


def test_pypi_project_uses_no_extra_index() -> None:
    data = tomllib.loads(project_toml("gg-tracker-stats", "0.1.0", "pypi"))
    assert "index" not in data["tool"]["uv"]
    assert "sources" not in data["tool"]


# --- where packages came from ------------------------------------------------------------


def test_lock_with_ours_from_testpypi_and_the_rest_from_pypi_passes() -> None:
    text = lock(("gg-tracker-mcp", TEST), ("gg-tracker-stats", TEST), ("pydantic", PYPI))
    assert lock_problems(text, "testpypi") == []


def test_a_dependency_from_testpypi_fails() -> None:
    text = lock(("gg-tracker-mcp", TEST), ("pydantic", TEST))
    (problem,) = lock_problems(text, "testpypi")
    assert problem.startswith("pydantic came from https://test.pypi.org/simple/")


def test_our_package_from_pypi_fails_a_testpypi_run() -> None:
    (problem,) = lock_problems(lock(("gg-tracker-stats", PYPI)), "testpypi")
    assert "gg-tracker-stats came from https://pypi.org/simple" in problem


def test_a_real_release_takes_everything_from_pypi() -> None:
    assert lock_problems(lock(("gg-tracker-stats", PYPI), ("httpx", PYPI)), "pypi") == []
    assert lock_problems(lock(("gg-tracker-stats", TEST)), "pypi") != []


# --- the run, with a fake uv -------------------------------------------------------------


class FakeUv:
    def __init__(self, lock_text: str, version_out: str, sync_failures: int = 0) -> None:
        self.lock_text, self.version_out, self.sync_failures = lock_text, version_out, sync_failures
        self.calls: list[list[str]] = []

    def __call__(self, cmd: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        cmd = list(cmd)
        self.calls.append(cmd)
        if cmd[1] == "sync":
            if self.sync_failures:
                self.sync_failures -= 1
                return subprocess.CompletedProcess(cmd, 1, "", "not found")
            (cwd / "uv.lock").write_text(self.lock_text, encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if "--version" in cmd:
            return subprocess.CompletedProcess(cmd, 0, self.version_out + "\n", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")


GOOD_LOCK = lock(("gg-tracker-mcp", TEST), ("gg-tracker-stats", TEST), ("mcp", PYPI))


def test_smoke_retries_until_the_upload_appears(tmp_path: Path) -> None:
    uv = FakeUv(GOOD_LOCK, "gg-tracker-mcp 0.1.0", sync_failures=2)
    waits: list[float] = []
    done = smoke("gg-tracker-mcp", "0.1.0", "testpypi", tmp_path, uv, wait=5, sleep=waits.append)
    assert waits == [5, 5]
    assert done[-1] == "imported gg_tracker_mcp, gg_tracker_stats"
    assert ["uv", "run", "--no-sync", "gg-tracker-mcp", "--version"] in uv.calls


def test_smoke_gives_up_after_the_last_attempt(tmp_path: Path) -> None:
    uv = FakeUv(GOOD_LOCK, "", sync_failures=99)
    with pytest.raises(SmokeError, match="could not install"):
        smoke("gg-tracker-mcp", "0.1.0", "testpypi", tmp_path, uv, attempts=3, sleep=lambda _: None)


def test_smoke_fails_on_a_wrong_version(tmp_path: Path) -> None:
    uv = FakeUv(GOOD_LOCK, "gg-tracker-mcp 0.0.9")
    with pytest.raises(SmokeError, match=re.escape("printed 'gg-tracker-mcp 0.0.9'")):
        smoke("gg-tracker-mcp", "0.1.0", "testpypi", tmp_path, uv)


def test_smoke_fails_when_a_dependency_came_from_testpypi(tmp_path: Path) -> None:
    uv = FakeUv(lock(("gg-tracker-mcp", TEST), ("mcp", TEST)), "gg-tracker-mcp 0.1.0")
    with pytest.raises(SmokeError, match="mcp came from"):
        smoke("gg-tracker-mcp", "0.1.0", "testpypi", tmp_path, uv)


def test_main_rejects_unknown_packages() -> None:
    with pytest.raises(SystemExit):
        main(["requests", "1.0", "--index", "pypi"])
