"""check_dist.py on synthetic wheels and sdists (no build, no network)."""

from __future__ import annotations

import dataclasses
import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from check_dist import (
    PACKAGES,
    ROOT,
    DistError,
    Fetch,
    check,
    environment,
    main,
    preflight,
    tag_version,
)

MCP = PACKAGES["gg-tracker-mcp"]
STATS = PACKAGES["gg-tracker-stats"]
LICENSE = b"MIT License\n\nCopyright (c) 2026\n"
README = (
    "# gg-tracker-mcp\n\nData: [football-data.co.uk](https://www.football-data.co.uk/). "
    "Help: [BeGambleAware](https://www.begambleaware.org/).\n"
)


def metadata(**override: str | list[str] | None) -> str:
    fields: dict[str, str | list[str] | None] = {
        "Metadata-Version": "2.4",
        "Name": "gg-tracker-mcp",
        "Version": "0.1.0",
        "Summary": "Read-only MCP server.",
        "License-Expression": "MIT",
        "Requires-Dist": ["gg-tracker-stats>=0.1,<0.2", "mcp>=2.3,<3"],
        "Requires-Python": ">=3.13",
        "Project-URL": [
            "Homepage, https://psyrrasg.github.io/gg-tracker/",
            "Repository, https://github.com/PsyrrasG/gg-tracker",
            "Issues, https://github.com/PsyrrasG/gg-tracker/issues",
        ],
        "Description-Content-Type": "text/markdown",
    }
    fields.update(override)
    lines = []
    for key, value in fields.items():
        for v in [value] if isinstance(value, str) else value or []:
            lines.append(f"{key}: {v}")
    return "\n".join(lines) + "\n\n" + README


def make_root(tmp: Path, version: str = "0.1.0", pkg_license: bytes = LICENSE) -> Path:
    root = tmp / "repo"
    project = root / MCP.project_dir
    project.mkdir(parents=True)
    (root / "LICENSE").write_bytes(LICENSE)
    (project / "LICENSE").write_bytes(pkg_license)
    (project / "pyproject.toml").write_text(
        f'[project]\nname = "gg-tracker-mcp"\nversion = "{version}"\n', encoding="utf-8"
    )
    return root


def make_wheel(
    dist: Path,
    meta: str | None = None,
    extra: tuple[str, ...] = (),
    drop: tuple[str, ...] = (),
    version: str = "0.1.0",
) -> None:
    info = f"gg_tracker_mcp-{version}.dist-info"
    files = {
        "gg_tracker_mcp/__init__.py": b"",
        "gg_tracker_mcp/server.py": b"",
        "gg_tracker_mcp/py.typed": b"",
        f"{info}/METADATA": (meta or metadata(Version=version)).encode(),
        f"{info}/entry_points.txt": b"[console_scripts]\n",
        f"{info}/licenses/LICENSE": LICENSE,
        f"{info}/WHEEL": b"",
        f"{info}/RECORD": b"",
    }
    files.update(dict.fromkeys(extra, b""))
    dist.mkdir(exist_ok=True)
    with zipfile.ZipFile(dist / f"gg_tracker_mcp-{version}-py3-none-any.whl", "w") as zf:
        for name, data in files.items():
            if name not in drop:
                zf.writestr(name, data)


def make_sdist(dist: Path, extra: tuple[str, ...] = (), version: str = "0.1.0") -> None:
    top = f"gg_tracker_mcp-{version}"
    names = [
        "PKG-INFO",
        "pyproject.toml",
        "pyproject.toml.orig",
        "README.md",
        "LICENSE",
        "src/gg_tracker_mcp/__init__.py",
        "src/gg_tracker_mcp/py.typed",
        *extra,
    ]
    dist.mkdir(exist_ok=True)
    with tarfile.open(dist / f"{top}.tar.gz", "w:gz") as tf:
        for name in names:
            member = tarfile.TarInfo(f"{top}/{name}")
            tf.addfile(member, io.BytesIO(b""))


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return make_root(tmp_path)


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    d = tmp_path / "dist"
    make_wheel(d)
    make_sdist(d)
    return d


def problems(dist: Path, root: Path, tag: str | None = None) -> str:
    with pytest.raises(DistError) as info:
        check(dist, MCP, tag, root)
    return str(info.value)


# --- versions and tags -------------------------------------------------------------------


def test_a_good_build_passes(dist: Path, root: Path) -> None:
    assert check(dist, MCP, "refs/tags/gg-tracker-mcp-v0.1.0", root) == "0.1.0"


@pytest.mark.parametrize(
    ("tag", "message"),
    [
        ("gg-tracker-mcp-v0.1.1", "tag says 0.1.1 but pyproject.toml says 0.1.0"),
        ("gg-tracker-stats-v0.1.0", "is not a gg-tracker-mcp release tag"),
        ("gg-tracker-mcp-v", "is not a gg-tracker-mcp release tag"),
    ],
)
def test_the_tag_must_name_this_package_and_version(
    dist: Path, root: Path, tag: str, message: str
) -> None:
    assert message in problems(dist, root, tag)


def test_tag_version() -> None:
    assert tag_version("refs/tags/gg-tracker-stats-v0.1.0", STATS) == "0.1.0"
    assert tag_version("gg-tracker-mcp-v1.2.3", MCP) == "1.2.3"


def test_builds_of_another_version_are_refused(dist: Path, root: Path) -> None:
    make_wheel(dist, version="0.0.9")
    assert "unexpected build output gg_tracker_mcp-0.0.9-py3-none-any.whl" in problems(dist, root)


def test_missing_files_are_reported(tmp_path: Path, root: Path) -> None:
    d = tmp_path / "empty"
    d.mkdir()
    text = problems(d, root)
    assert "missing gg_tracker_mcp-0.1.0-py3-none-any.whl" in text
    assert "missing gg_tracker_mcp-0.1.0.tar.gz" in text


# --- contents ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "extra",
    [
        "gg_tracker_mcp/__pycache__/server.cpython-313.pyc",
        "gg_tracker_mcp/tests/test_server.py",
        "gg_tracker_mcp/data.json",
        "conftest.py",
        "other_module/__init__.py",
    ],
)
def test_the_wheel_ships_only_the_package(tmp_path: Path, root: Path, extra: str) -> None:
    d = tmp_path / "dist"
    make_wheel(d, extra=(extra,))
    make_sdist(d)
    assert extra in problems(d, root)


def test_listed_package_data_may_ship_and_nothing_else(tmp_path: Path, root: Path) -> None:
    with_config = dataclasses.replace(MCP, package_data=("gg_tracker_mcp/config.json",))
    d = tmp_path / "dist"
    make_wheel(d, extra=("gg_tracker_mcp/config.json",))
    make_sdist(d, extra=("src/gg_tracker_mcp/config.json",))
    assert check(d, with_config, None, root) == "0.1.0"
    make_wheel(d, extra=("gg_tracker_mcp/config.json", "gg_tracker_mcp/other.json"))
    with pytest.raises(DistError) as info:
        check(d, with_config, None, root)
    assert "should not ship gg_tracker_mcp/other.json" in str(info.value)
    assert "config.json" not in str(info.value)


def test_stats_package_data_lists_exactly_its_json_files() -> None:
    src = ROOT / STATS.project_dir / "src"
    on_disk = sorted(p.relative_to(src).as_posix() for p in src.rglob("*.json"))
    assert sorted(STATS.package_data) == on_disk
    assert MCP.package_data == ()


def test_the_wheel_needs_py_typed_and_the_license(tmp_path: Path, root: Path) -> None:
    d = tmp_path / "dist"
    make_wheel(
        d, drop=("gg_tracker_mcp/py.typed", "gg_tracker_mcp-0.1.0.dist-info/licenses/LICENSE")
    )
    make_sdist(d)
    text = problems(d, root)
    assert "wheel: missing gg_tracker_mcp/py.typed" in text
    assert "wheel: missing gg_tracker_mcp-0.1.0.dist-info/licenses/LICENSE" in text


@pytest.mark.parametrize("extra", ["tests/test_server.py", "notes.txt", "data/raw/E0.csv"])
def test_the_sdist_ships_only_sources_and_docs(tmp_path: Path, root: Path, extra: str) -> None:
    d = tmp_path / "dist"
    make_wheel(d)
    make_sdist(d, extra=(extra,))
    assert extra in problems(d, root)


def test_the_package_license_must_match_the_repo(tmp_path: Path, dist: Path) -> None:
    root = make_root(tmp_path, pkg_license=b"Apache\n")
    assert "apps/mcp/LICENSE differs from the repo's LICENSE" in problems(dist, root)


# --- metadata ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"Requires-Python": ">=3.12"}, "Requires-Python is '>=3.12'"),
        ({"License-Expression": None}, "License-Expression is None"),
        ({"Description-Content-Type": "text/x-rst"}, "Description-Content-Type"),
        ({"Summary": " "}, "Summary is empty"),
        ({"Project-URL": ["Homepage, https://x"]}, "missing Project-URL Repository"),
        ({"Requires-Dist": ["gg-tracker-stats"]}, "missing Requires-Dist gg-tracker-stats>=0.1"),
    ],
)
def test_metadata_is_complete(
    tmp_path: Path, root: Path, override: dict[str, str | list[str] | None], message: str
) -> None:
    d = tmp_path / "dist"
    make_wheel(d, meta=metadata(**override))
    make_sdist(d)
    assert message in problems(d, root)


def test_the_readme_credits_the_data_and_has_no_relative_links(tmp_path: Path, root: Path) -> None:
    d = tmp_path / "dist"
    meta = metadata().split("\n\n")[0] + "\n\n# x\n\nSee [ADR](../../docs/adr/0011.md).\n"
    make_wheel(d, meta=meta)
    make_sdist(d)
    text = problems(d, root)
    assert "doesn't mention football-data.co.uk" in text
    assert "doesn't mention begambleaware.org" in text
    assert "relative link '../../docs/adr/0011.md'" in text


# --- index checks ------------------------------------------------------------------------


def fake_index(releases: dict[str, list[str]]) -> Fetch:
    def fetch(url: str) -> dict[str, object] | None:
        for name, versions in releases.items():
            if url.endswith(f"/pypi/{name}/json"):
                return {"releases": {v: [{"filename": "x"}] for v in versions}}
        return None

    return fetch


def test_preflight_passes_when_stats_is_there_and_mcp_is_new() -> None:
    fetch = fake_index({"gg-tracker-stats": ["0.1.0"]})
    assert preflight(MCP, "testpypi", "0.1.0", fetch) == []


def test_preflight_refuses_a_version_that_is_already_uploaded() -> None:
    fetch = fake_index({"gg-tracker-stats": ["0.1.0"]})
    (problem,) = preflight(STATS, "pypi", "0.1.0", fetch)
    assert "already on pypi" in problem


@pytest.mark.parametrize(
    ("stats_versions", "ok"),
    [
        ([], False),
        (["0.1.0rc1", "0.1.0.dev1"], False),  # pre-releases don't satisfy >=0.1
        (["0.2.0"], False),
        (["0.0.9"], False),
        (["0.1.0.post1"], True),
        (["0.1"], True),
        (["0.1.3", "0.2.0"], True),
    ],
)
def test_mcp_needs_a_stats_release_in_range(stats_versions: list[str], ok: bool) -> None:
    fetch = fake_index({"gg-tracker-stats": stats_versions})
    result = preflight(MCP, "pypi", "0.1.0", fetch)
    assert (result == []) is ok


def test_environment_names_match_the_trusted_publishers() -> None:
    assert {environment(p, i) for p in PACKAGES.values() for i in ("pypi", "testpypi")} == {
        "pypi-stats",
        "pypi-mcp",
        "testpypi-stats",
        "testpypi-mcp",
    }


def test_env_writes_github_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert (
        main(["env", "--package", "gg-tracker-mcp", "--index", "testpypi", "--github-output"]) == 0
    )
    text = out.read_text(encoding="utf-8")
    assert "environment=testpypi-mcp\n" in text
    assert "repository_url=https://test.pypi.org/legacy/\n" in text
    assert "index_url=https://test.pypi.org/simple/\n" in text


def test_the_real_packages_ship_the_repo_license() -> None:
    for p in PACKAGES.values():
        assert (ROOT / p.project_dir / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
