"""Tests for scripts/stage_site_data.py: copying the data branch into the built site."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from stage_site_data import StageError, expected_version, main, stage

REPO = Path(__file__).resolve().parents[2]
SCHEMAS = REPO / "schemas"
GOLDEN = REPO / "packages" / "gg-tracker-stats" / "tests" / "fixtures" / "expected"


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """A data-branch checkout: the golden export plus a README and a .git folder."""
    data = Path(shutil.copytree(GOLDEN, tmp_path / "data-branch"))
    (data / "README.md").write_text("# data\n", encoding="utf-8")
    (data / ".git").mkdir()
    (data / ".git" / "HEAD").write_text("ref: refs/heads/data\n", encoding="utf-8")
    return data


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    built = tmp_path / "dist"
    built.mkdir()
    (built / "index.html").write_text("<!doctype html>", encoding="utf-8")
    return built


def edit_index(checkout: Path, **changes: object) -> None:
    path = checkout / "index.json"
    index = json.loads(path.read_text(encoding="utf-8"))
    index.update(changes)
    path.write_text(json.dumps(index), encoding="utf-8")


def test_expected_version_comes_from_the_index_schema() -> None:
    assert expected_version(SCHEMAS) == 1


def test_stages_index_and_listed_league_files_only(checkout: Path, dist: Path) -> None:
    staged = stage(checkout, dist, SCHEMAS)
    assert staged.files == [
        "index.json",
        "leagues/E0.json",
        "leagues/SP1.json",
        "leagues/I1.json",
        "leagues/D1.json",
        "matches/E0.json",
        "matches/SP1.json",
        "matches/I1.json",
        "matches/D1.json",
    ]
    assert staged.season == "2026-27"
    assert staged.schema_version == 1
    copied = sorted(p.relative_to(dist / "data").as_posix() for p in (dist / "data").rglob("*"))
    assert copied == sorted([*staged.files, "leagues", "matches"])
    for name in staged.files:
        assert (dist / "data" / name).read_bytes() == (checkout / name).read_bytes()
    assert (dist / "index.html").is_file()


def test_restaging_replaces_old_data(checkout: Path, dist: Path) -> None:
    (dist / "data" / "leagues").mkdir(parents=True)
    (dist / "data" / "leagues" / "OLD.json").write_text("{}", encoding="utf-8")
    stage(checkout, dist, SCHEMAS)
    assert not (dist / "data" / "leagues" / "OLD.json").exists()


def test_a_missing_checkout_says_to_run_update_data(tmp_path: Path, dist: Path) -> None:
    with pytest.raises(StageError, match=r"no data branch checkout.*update-data\.yml"):
        stage(tmp_path / "nowhere", dist, SCHEMAS)


def test_a_missing_build_says_to_build(checkout: Path, tmp_path: Path) -> None:
    with pytest.raises(StageError, match="pnpm build"):
        stage(checkout, tmp_path / "no-dist", SCHEMAS)


def test_a_missing_index_is_clear(checkout: Path, dist: Path) -> None:
    (checkout / "index.json").unlink()
    with pytest.raises(StageError, match=r"data branch index\.json not found"):
        stage(checkout, dist, SCHEMAS)


def test_bad_json_is_clear(checkout: Path, dist: Path) -> None:
    (checkout / "index.json").write_text("{oops", encoding="utf-8")
    with pytest.raises(StageError, match="can't be read as JSON"):
        stage(checkout, dist, SCHEMAS)


def test_a_json_array_is_rejected(checkout: Path, dist: Path) -> None:
    (checkout / "index.json").write_text("[]", encoding="utf-8")
    with pytest.raises(StageError, match="not a JSON object"):
        stage(checkout, dist, SCHEMAS)


def test_another_schema_version_is_refused_and_nothing_is_copied(
    checkout: Path, dist: Path
) -> None:
    edit_index(checkout, schema_version=2)
    with pytest.raises(StageError, match=r"schema_version 2 but this site expects 1"):
        stage(checkout, dist, SCHEMAS)
    assert not (dist / "data").exists()


def test_an_index_without_leagues_is_refused(checkout: Path, dist: Path) -> None:
    edit_index(checkout, leagues=[])
    with pytest.raises(StageError, match="lists no leagues"):
        stage(checkout, dist, SCHEMAS)


def test_a_missing_league_file_is_named(checkout: Path, dist: Path) -> None:
    (checkout / "leagues" / "I1.json").unlink()
    with pytest.raises(StageError, match=r"missing files.*leagues/I1\.json"):
        stage(checkout, dist, SCHEMAS)


@pytest.mark.parametrize(
    "bad",
    ["../secret.json", "/etc/passwd.json", "leagues/../../x.json", "leagues\\E0.json", "", 3],
)
def test_unsafe_league_paths_are_refused(checkout: Path, dist: Path, bad: object) -> None:
    edit_index(checkout, leagues=[{"code": "E0", "file": bad}])
    with pytest.raises(StageError, match="file path"):
        stage(checkout, dist, SCHEMAS)


def test_non_json_league_paths_are_refused(checkout: Path, dist: Path) -> None:
    edit_index(checkout, leagues=[{"code": "E0", "file": "README.md"}])
    with pytest.raises(StageError, match="unsafe file path"):
        stage(checkout, dist, SCHEMAS)


def test_cli_writes_github_output(
    checkout: Path,
    dist: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "github-output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    args = [str(checkout), str(dist), "--schemas", str(SCHEMAS), "--github-output"]
    assert main(args) == 0
    assert output.read_text(encoding="utf-8") == "schema_version=1\n"
    assert "Staged 9 files" in capsys.readouterr().out


def test_cli_without_github_output_flag_leaves_it_alone(
    checkout: Path, dist: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "github-output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    assert main([str(checkout), str(dist), "--schemas", str(SCHEMAS)]) == 0
    assert not output.exists()


def test_cli_reports_errors(tmp_path: Path, dist: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(tmp_path / "nowhere"), str(dist), "--schemas", str(SCHEMAS)]) == 1
    assert capsys.readouterr().err.startswith("Error: no data branch checkout")


# --- findings.json ------------------------------------------------------------------------

FINDINGS_GOLDEN = GOLDEN.parent / "expected_findings" / "findings.json"


def test_findings_are_staged_when_the_branch_has_them(checkout: Path, dist: Path) -> None:
    shutil.copyfile(FINDINGS_GOLDEN, checkout / "findings.json")
    staged = stage(checkout, dist, SCHEMAS)
    assert staged.findings
    assert staged.files[-1] == "findings.json"
    assert (dist / "data" / "findings.json").read_bytes() == FINDINGS_GOLDEN.read_bytes()


def test_missing_findings_are_only_noted(
    checkout: Path, dist: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(checkout), str(dist), "--schemas", str(SCHEMAS)]) == 0
    assert not (dist / "data" / "findings.json").exists()
    assert "no findings.json on the data branch yet" in capsys.readouterr().out


def test_findings_with_another_schema_version_are_refused(checkout: Path, dist: Path) -> None:
    findings = json.loads(FINDINGS_GOLDEN.read_text(encoding="utf-8"))
    findings["schema_version"] = 2
    (checkout / "findings.json").write_text(json.dumps(findings), encoding="utf-8")
    with pytest.raises(StageError, match=r"findings\.json has schema_version 2"):
        stage(checkout, dist, SCHEMAS)


# --- matches files ------------------------------------------------------------------------


def test_older_data_without_matches_files_still_stages(checkout: Path, dist: Path) -> None:
    index = json.loads((checkout / "index.json").read_text(encoding="utf-8"))
    for entry in index["leagues"]:
        del entry["matches_file"]
    (checkout / "index.json").write_text(json.dumps(index), encoding="utf-8")
    staged = stage(checkout, dist, SCHEMAS)
    assert not any(f.startswith("matches/") for f in staged.files)
    assert not (dist / "data" / "matches").exists()


def test_an_unsafe_matches_path_is_refused(checkout: Path, dist: Path) -> None:
    index = json.loads((checkout / "index.json").read_text(encoding="utf-8"))
    index["leagues"][0]["matches_file"] = "../secrets.json"
    (checkout / "index.json").write_text(json.dumps(index), encoding="utf-8")
    with pytest.raises(StageError, match="unsafe file path"):
        stage(checkout, dist, SCHEMAS)


def test_a_listed_matches_file_must_exist(checkout: Path, dist: Path) -> None:
    (checkout / "matches" / "I1.json").unlink()
    with pytest.raises(StageError, match=r"matches/I1\.json"):
        stage(checkout, dist, SCHEMAS)


# --- fixtures.json ------------------------------------------------------------------------

FIXTURES_GOLDEN = GOLDEN.parent / "expected_fixtures" / "fixtures.json"


def test_fixtures_are_staged_when_the_branch_has_them(checkout: Path, dist: Path) -> None:
    shutil.copyfile(FIXTURES_GOLDEN, checkout / "fixtures.json")
    staged = stage(checkout, dist, SCHEMAS)
    assert staged.fixtures
    assert staged.files[-1] == "fixtures.json"
    assert (dist / "data" / "fixtures.json").read_bytes() == FIXTURES_GOLDEN.read_bytes()


def test_missing_fixtures_are_only_noted(
    checkout: Path, dist: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(checkout), str(dist), "--schemas", str(SCHEMAS)]) == 0
    assert not (dist / "data" / "fixtures.json").exists()
    assert "no fixtures.json on the data branch yet" in capsys.readouterr().out


def test_fixtures_with_another_schema_version_are_refused(checkout: Path, dist: Path) -> None:
    fixtures = json.loads(FIXTURES_GOLDEN.read_text(encoding="utf-8"))
    fixtures["schema_version"] = 2
    (checkout / "fixtures.json").write_text(json.dumps(fixtures), encoding="utf-8")
    with pytest.raises(StageError, match=r"fixtures\.json has schema_version 2"):
        stage(checkout, dist, SCHEMAS)
    assert not (dist / "data").exists()


def test_fixtures_version_comes_from_their_own_schema() -> None:
    assert expected_version(SCHEMAS, "fixtures.schema.json") == 1
