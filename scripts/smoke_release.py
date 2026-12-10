"""Install a just-published gg-tracker package in a fresh project and check that it runs.

    python scripts/smoke_release.py PACKAGE VERSION --index pypi|testpypi
                                    [--attempts 10] [--wait 30]

The release workflow's smoke job runs this after each upload, and docs/RELEASING.md uses
it for checking by hand. It writes a throwaway uv project in a temp directory, installs
exactly PACKAGE==VERSION into it, then:
- runs the console script's `--version` and checks it prints "PACKAGE VERSION",
- imports the package (and gg_tracker_stats, which gg-tracker-mcp depends on),
- reads the project's uv.lock to check where every package came from.

**TestPyPI is used only for our own packages.** Anyone can upload anything to TestPyPI,
including look-alike copies of popular packages. So the project pins gg-tracker-stats
and gg-tracker-mcp to an *explicit* TestPyPI index (used for those two names and nothing
else), and every other dependency comes from PyPI. The lock check fails the run if any
package came from somewhere else. Never put TestPyPI first with `--index-strategy
first-index` or `--extra-index-url`: any dependency TestPyPI also hosts would be taken
from it.

A new upload can take a minute or two to appear in the index, so installing is retried.
Only the standard library is used (plus the `uv` command).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

OURS: Final = ("gg-tracker-stats", "gg-tracker-mcp")
SCRIPTS: Final = {"gg-tracker-stats": "gg-tracker", "gg-tracker-mcp": "gg-tracker-mcp"}
MODULES: Final = {"gg-tracker-stats": "gg_tracker_stats", "gg-tracker-mcp": "gg_tracker_mcp"}
REGISTRIES: Final = {
    "pypi": "https://pypi.org/simple",
    "testpypi": "https://test.pypi.org/simple/",
}
# Environment variables that could add or reorder indexes behind our back.
UV_INDEX_VARS: Final = (
    "UV_INDEX",
    "UV_INDEX_URL",
    "UV_DEFAULT_INDEX",
    "UV_EXTRA_INDEX_URL",
    "UV_INDEX_STRATEGY",
    "UV_FIND_LINKS",
    "PIP_INDEX_URL",
    "PIP_EXTRA_INDEX_URL",
    "VIRTUAL_ENV",
)

Run = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


class SmokeError(Exception):
    """The published package doesn't install or run; the message says what failed."""


def project_toml(package: str, version: str, index: str) -> str:
    """The throwaway project: PACKAGE==VERSION, our packages pinned to the chosen index."""
    ours = [package] + (["gg-tracker-stats"] if package == "gg-tracker-mcp" else [])
    # gg-tracker-mcp's dependency gg-tracker-stats is listed directly too, so its index pin
    # below certainly applies; the version comes from gg-tracker-mcp's own range.
    deps = [f"{package}=={version}", *ours[1:]]
    lines = [
        "[project]",
        'name = "gg-tracker-release-smoke"',
        'version = "0"',
        'requires-python = ">=3.13"',
        "dependencies = [" + ", ".join(f'"{d}"' for d in deps) + "]",
        "",
        "[tool.uv]",
        "package = false",
    ]
    if index == "testpypi":
        lines += [
            "",
            "# Explicit: used only for the packages pinned to it in [tool.uv.sources].",
            "[[tool.uv.index]]",
            'name = "testpypi"',
            f'url = "{REGISTRIES["testpypi"]}"',
            "explicit = true",
            "",
            "[tool.uv.sources]",
            *(f'{name} = {{ index = "testpypi" }}' for name in ours),
        ]
    return "\n".join(lines) + "\n"


def lock_problems(lock_text: str, index: str) -> list[str]:
    """Packages in uv.lock that came from the wrong index (ours from `index`, others PyPI)."""
    lock = tomllib.loads(lock_text)
    problems = []
    for pkg in lock.get("package", []):
        name, source = pkg.get("name"), pkg.get("source", {})
        if source.get("virtual") or source.get("editable"):
            continue  # the throwaway project itself
        registry = source.get("registry")
        want = REGISTRIES[index] if name in OURS else REGISTRIES["pypi"]
        if registry is None or registry.rstrip("/") != want.rstrip("/"):
            problems.append(f"{name} came from {registry or source}, expected {want}")
    return problems


def _run(cmd: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k not in UV_INDEX_VARS}
    return subprocess.run(list(cmd), cwd=cwd, env=env, capture_output=True, text=True, check=False)


def smoke(
    package: str,
    version: str,
    index: str,
    workdir: Path,
    run: Run = _run,
    attempts: int = 10,
    wait: float = 30,
    sleep: Callable[[float], None] = time.sleep,
) -> list[str]:
    """Install and check; returns what was verified, raises SmokeError on failure."""
    (workdir / "pyproject.toml").write_text(project_toml(package, version, index), "utf-8")
    sync = ["uv", "sync", "--no-cache", "--python", "3.13"]
    for attempt in range(1, attempts + 1):
        result = run(sync, workdir)
        if result.returncode == 0:
            break
        if attempt == attempts:
            raise SmokeError(
                f"could not install {package}=={version} from {index}:\n{result.stderr}"
            )
        print(f"not installable yet (attempt {attempt}/{attempts}); retrying in {wait:.0f}s")
        sleep(wait)

    done = [f"installed {package}=={version} from {index}"]
    if problems := lock_problems((workdir / "uv.lock").read_text("utf-8"), index):
        raise SmokeError("wrong package sources:\n" + "\n".join(f"  - {p}" for p in problems))
    done.append("every package came from the expected index")

    result = run(["uv", "run", "--no-sync", SCRIPTS[package], "--version"], workdir)
    printed = result.stdout.strip()
    if result.returncode != 0 or printed != f"{package} {version}":
        raise SmokeError(f"`{SCRIPTS[package]} --version` printed {printed!r}: {result.stderr}")
    done.append(f"`{SCRIPTS[package]} --version` printed {printed!r}")

    modules = [MODULES[package]] + (["gg_tracker_stats"] if package == "gg-tracker-mcp" else [])
    code = "; ".join(f"import {m}" for m in modules)
    if package == "gg-tracker-mcp":
        code += "; from gg_tracker_mcp.server import build_server"
    result = run(["uv", "run", "--no-sync", "python", "-c", code], workdir)
    if result.returncode != 0:
        raise SmokeError(f"import failed: {result.stderr}")
    done.append(f"imported {', '.join(modules)}")
    return done


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke-test a published gg-tracker package.")
    parser.add_argument("package", choices=OURS)
    parser.add_argument("version")
    parser.add_argument("--index", required=True, choices=sorted(REGISTRIES))
    parser.add_argument("--attempts", type=int, default=10)
    parser.add_argument("--wait", type=float, default=30, help="seconds between attempts")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="gg-tracker-smoke-") as tmp:
        try:
            for line in smoke(
                args.package,
                args.version,
                args.index,
                Path(tmp),
                attempts=args.attempts,
                wait=args.wait,
            ):
                print(f"ok: {line}")
        except SmokeError as exc:
            print(f"smoke_release: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
