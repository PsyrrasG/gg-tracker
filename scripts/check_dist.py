"""Check gg-tracker's built packages before they are published (ADR-0012).

    python scripts/check_dist.py check DIST_DIR --package NAME [--tag TAG]
    python scripts/check_dist.py env --package NAME --index pypi|testpypi [--github-output]
    python scripts/check_dist.py preflight --package NAME --index pypi|testpypi

`check` looks inside the wheel and the sdist that `uv build --package NAME` wrote:
- **Versions:** the name and version match the package's pyproject.toml, and the tag, when
  given (`gg-tracker-mcp-v0.1.0` must hold version 0.1.0).
- **Contents:** the wheel holds only the package's module and its dist-info, with
  `py.typed` and the license. Neither file carries tests, caches or data files, except
  the config files a package lists by exact path in `package_data` (ADR-0015).
- **Metadata:** Requires-Python, License-Expression, the three project URLs and a
  Markdown README that credits football-data.co.uk, carries the responsible-gambling link
  and has no relative links (they break on PyPI). Required dependencies are present, such
  as gg-tracker-mcp's `gg-tracker-stats>=0.1,<0.2`.
- **License:** the package's LICENSE is identical to the repo's.

`env` names the GitHub environment for a package and index (`testpypi-mcp`), plus the
index URLs. `preflight` asks the index's JSON API whether the version is already there
(an upload would fail) and, for gg-tracker-mcp, whether a matching gg-tracker-stats
release exists (stats must be released first).

Only the standard library is used.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tarfile
import tomllib
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from email.message import Message
from email.parser import HeaderParser
from pathlib import Path, PurePosixPath
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[1]
USER_AGENT: Final = "gg-tracker-release-check"


@dataclass(frozen=True)
class Package:
    name: str
    short: str  # used in environment names: pypi-<short>
    project_dir: str  # relative to the repo root
    module: str
    requires: tuple[str, ...] = ()  # Requires-Dist lines that must be present exactly
    needs: tuple[str, str, str] | None = None  # (dependency, min, max) released first
    # Data files the code reads at runtime, by exact path inside the wheel. Anything else
    # with a forbidden suffix (.json, .csv, ...) still fails the check.
    package_data: tuple[str, ...] = ()


PACKAGES: Final = {
    p.name: p
    for p in (
        Package(
            "gg-tracker-stats",
            "stats",
            "packages/gg-tracker-stats",
            "gg_tracker_stats",
            package_data=(
                "gg_tracker_stats/fixtures/competitions.json",
                "gg_tracker_stats/fixtures/team_maps/football-data.org.json",
            ),
        ),
        Package(
            "gg-tracker-mcp",
            "mcp",
            "apps/mcp",
            "gg_tracker_mcp",
            requires=("gg-tracker-stats>=0.1,<0.2",),
            needs=("gg-tracker-stats", "0.1", "0.2"),
        ),
    )
}

INDEXES: Final = {
    "pypi": ("https://pypi.org", "https://upload.pypi.org/legacy/"),
    "testpypi": ("https://test.pypi.org", "https://test.pypi.org/legacy/"),
}
PROJECT_URLS: Final = ("Homepage", "Repository", "Issues")
README_MUST_MENTION: Final = ("football-data.co.uk", "begambleaware.org")
FORBIDDEN_PARTS: Final = ("__pycache__", "tests", "conftest.py")
FORBIDDEN_SUFFIXES: Final = (".pyc", ".csv", ".json", ".log")
SDIST_EXTRA: Final = frozenset({"PKG-INFO", "pyproject.toml", "pyproject.toml.orig"})


class DistError(Exception):
    """A built package isn't fit to publish; the message lists every problem."""


def normalise(name: str) -> str:
    """The file-name form of a distribution name: gg-tracker-mcp -> gg_tracker_mcp."""
    return re.sub(r"[-_.]+", "_", name).lower()


def pyproject_version(package: Package, root: Path = ROOT) -> str:
    data = tomllib.loads((root / package.project_dir / "pyproject.toml").read_text("utf-8"))
    version = data["project"]["version"]
    if not isinstance(version, str):
        raise DistError(f"{package.name}: project.version is not a string")
    return version


def tag_version(tag: str, package: Package) -> str:
    """0.1.0 from refs/tags/gg-tracker-mcp-v0.1.0 or gg-tracker-mcp-v0.1.0."""
    name = tag.removeprefix("refs/tags/")
    prefix = f"{package.name}-v"
    if not name.startswith(prefix) or len(name) == len(prefix):
        raise DistError(f"tag {name!r} is not a {package.name} release tag ({prefix}X.Y.Z)")
    return name.removeprefix(prefix)


def _bad_path(path: str, allowed: frozenset[str] = frozenset()) -> bool:
    if path in allowed:
        return False
    parts = PurePosixPath(path).parts
    return any(p in FORBIDDEN_PARTS or p.startswith("test_") for p in parts) or path.endswith(
        FORBIDDEN_SUFFIXES
    )


def wheel_problems(names: Sequence[str], package: Package, version: str) -> list[str]:
    dist_info = f"{normalise(package.name)}-{version}.dist-info"
    allowed_tops = {package.module, dist_info}
    problems = [f"wheel: unexpected file {n}" for n in names if n.split("/")[0] not in allowed_tops]
    allowed = frozenset(package.package_data)
    problems += [f"wheel: should not ship {n}" for n in names if _bad_path(n, allowed)]
    for required in (
        f"{package.module}/__init__.py",
        f"{package.module}/py.typed",
        f"{dist_info}/licenses/LICENSE",
        f"{dist_info}/METADATA",
        f"{dist_info}/entry_points.txt",
    ):
        if required not in names:
            problems.append(f"wheel: missing {required}")
    return problems


def sdist_problems(names: Sequence[str], package: Package, version: str) -> list[str]:
    top = f"{normalise(package.name)}-{version}"
    problems = [f"sdist: outside {top}/: {n}" for n in names if n.split("/")[0] != top]
    allowed = frozenset(f"{top}/src/{p}" for p in package.package_data)
    problems += [f"sdist: should not ship {n}" for n in names if _bad_path(n, allowed)]
    for n in names:
        rest = n.split("/", 1)[1] if "/" in n else ""
        if rest and "/" not in rest and rest not in SDIST_EXTRA | {"README.md", "LICENSE"}:
            problems.append(f"sdist: unexpected top-level file {n}")
        if rest and "/" in rest and not rest.startswith(f"src/{package.module}"):
            problems.append(f"sdist: unexpected file {n}")
    for required in ("PKG-INFO", "README.md", "LICENSE", f"src/{package.module}/py.typed"):
        if f"{top}/{required}" not in names:
            problems.append(f"sdist: missing {required}")
    return problems


def metadata_problems(meta: Message, body: str, package: Package, version: str) -> list[str]:
    problems: list[str] = []
    expect = {
        "Name": package.name,
        "Version": version,
        "Requires-Python": ">=3.13",
        "License-Expression": "MIT",
        "Description-Content-Type": "text/markdown",
    }
    for key, want in expect.items():
        if meta.get(key) != want:
            problems.append(f"metadata: {key} is {meta.get(key)!r}, expected {want!r}")
    if not (meta.get("Summary") or "").strip():
        problems.append("metadata: Summary is empty")
    urls = {u.split(",", 1)[0].strip() for u in meta.get_all("Project-URL") or []}
    problems += [f"metadata: missing Project-URL {u}" for u in PROJECT_URLS if u not in urls]
    requires = set(meta.get_all("Requires-Dist") or [])
    problems += [
        f"metadata: missing Requires-Dist {r}" for r in package.requires if r not in requires
    ]
    if not body.strip():
        problems.append("metadata: the README (long description) is empty")
    lowered = body.lower()
    problems += [f"README: doesn't mention {m}" for m in README_MUST_MENTION if m not in lowered]
    for link in re.findall(r"\]\(([^)\s]+)\)", body):
        if not re.match(r"(https?|mailto):", link) and not link.startswith("#"):
            problems.append(f"README: relative link {link!r} won't work on PyPI")
    return problems


def _read_wheel(
    path: Path, package: Package, version: str
) -> tuple[list[str], Message, str, bytes]:
    dist_info = f"{normalise(package.name)}-{version}.dist-info"
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        raw = (
            zf.read(f"{dist_info}/METADATA").decode("utf-8")
            if f"{dist_info}/METADATA" in names
            else ""
        )
        lic = (
            zf.read(f"{dist_info}/licenses/LICENSE")
            if f"{dist_info}/licenses/LICENSE" in names
            else b""
        )
    head, _, body = raw.partition("\n\n")
    return names, HeaderParser().parsestr(head), body, lic


def _read_sdist(path: Path) -> list[str]:
    with tarfile.open(path) as tf:
        return [m.name for m in tf.getmembers() if m.isfile()]


def check(dist: Path, package: Package, tag: str | None = None, root: Path = ROOT) -> str:
    """Every problem with the built files, raised together; the version when all is well."""
    version = pyproject_version(package, root)
    problems: list[str] = []
    if tag is not None:
        try:
            if (tagged := tag_version(tag, package)) != version:
                problems.append(f"tag says {tagged} but pyproject.toml says {version}")
        except DistError as exc:
            problems.append(str(exc))
    stem = f"{normalise(package.name)}-{version}"
    wheel, sdist = dist / f"{stem}-py3-none-any.whl", dist / f"{stem}.tar.gz"
    others = sorted(
        p.name for p in dist.glob(f"{normalise(package.name)}-*") if p not in (wheel, sdist)
    )
    problems += [f"unexpected build output {n} (another version?)" for n in others]
    for path in (wheel, sdist):
        if not path.is_file():
            problems.append(f"missing {path.name} in {dist}")
    root_license = (root / "LICENSE").read_bytes()
    if (root / package.project_dir / "LICENSE").read_bytes() != root_license:
        problems.append(f"{package.project_dir}/LICENSE differs from the repo's LICENSE")
    if wheel.is_file():
        names, meta, body, lic = _read_wheel(wheel, package, version)
        problems += wheel_problems(names, package, version)
        problems += metadata_problems(meta, body, package, version)
        if lic and lic != root_license:
            problems.append("wheel: LICENSE differs from the repo's LICENSE")
    if sdist.is_file():
        problems += sdist_problems(_read_sdist(sdist), package, version)
    if problems:
        raise DistError(f"{package.name} {version}:\n" + "\n".join(f"  - {p}" for p in problems))
    return version


# --- index checks (network: the index's public JSON API only) ----------------------------

Fetch = Callable[[str], dict[str, object] | None]


def fetch_json(url: str) -> dict[str, object] | None:
    """The JSON at url, or None on 404."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    if not isinstance(data, dict):
        raise DistError(f"{url} did not return a JSON object")
    return data


def _release_versions(base: str, name: str, fetch: Fetch) -> list[str]:
    data = fetch(f"{base}/pypi/{name}/json")
    releases = data.get("releases") if data else None
    return [v for v, files in releases.items() if files] if isinstance(releases, dict) else []


def _key(version: str) -> tuple[int, ...] | None:
    """X.Y.Z of a final or post release (0.1.0.post1 -> (0, 1, 0)); None for pre-releases.

    Pre-releases (0.1.0rc1, 0.1.0.dev1, 0.1.0a1) sort below 0.1.0 and don't satisfy
    ">=0.1", so they never count as an available dependency.
    """
    release = version.split(".post")[0]
    if not re.fullmatch(r"\d+(\.\d+)*", release):
        return None
    numbers = tuple(int(x) for x in release.split("."))
    return numbers + (0,) * (3 - len(numbers))


def _in_range(version: str, low: str, high: str) -> bool:
    key, lo, hi = _key(version), _key(low), _key(high)
    return key is not None and lo is not None and hi is not None and lo <= key < hi


def preflight(package: Package, index: str, version: str, fetch: Fetch = fetch_json) -> list[str]:
    """Problems that would make an upload to `index` fail or leave a broken install."""
    base = INDEXES[index][0]
    problems: list[str] = []
    if version in _release_versions(base, package.name, fetch):
        problems.append(
            f"{package.name} {version} is already on {index}; versions can't be re-uploaded. "
            "Bump the version (see docs/RELEASING.md)."
        )
    if package.needs:
        dep, low, high = package.needs
        found = [v for v in _release_versions(base, dep, fetch) if _in_range(v, low, high)]
        if not found:
            problems.append(f"no {dep} release >={low},<{high} on {index}: release {dep} first.")
    return problems


def environment(package: Package, index: str) -> str:
    """The GitHub environment (and PyPI trusted publisher) for a package and index."""
    return f"{index}-{package.short}"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check gg-tracker's built packages.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_check = sub.add_parser("check", help="check the wheel and sdist in DIST_DIR")
    p_check.add_argument("dist", type=Path)
    p_env = sub.add_parser("env", help="print the environment and index URLs")
    p_pre = sub.add_parser("preflight", help="check the target index before uploading")
    for p in (p_check, p_env, p_pre):
        p.add_argument("--package", required=True, choices=sorted(PACKAGES))
    p_check.add_argument("--tag", help="the release tag, e.g. gg-tracker-mcp-v0.1.0")
    for p in (p_env, p_pre):
        p.add_argument("--index", required=True, choices=sorted(INDEXES))
    p_env.add_argument("--github-output", action="store_true", help="append to $GITHUB_OUTPUT")
    args = parser.parse_args(argv)
    package = PACKAGES[args.package]

    try:
        if args.command == "check":
            version = check(args.dist, package, args.tag)
            print(f"ok: {package.name} {version} (wheel and sdist)")
        elif args.command == "env":
            base, upload = INDEXES[args.index]
            lines = {
                "environment": environment(package, args.index),
                "repository_url": upload,
                "index_url": f"{base}/simple/",
                "version": pyproject_version(package),
            }
            text = "".join(f"{k}={v}\n" for k, v in lines.items())
            if args.github_output:
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
                    out.write(text)
            print(text, end="")
        else:
            version = pyproject_version(package)
            if problems := preflight(package, args.index, version):
                raise DistError("\n".join(problems))
            print(f"ok: {package.name} {version} can be uploaded to {args.index}")
    except DistError as exc:
        print(f"check_dist: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
