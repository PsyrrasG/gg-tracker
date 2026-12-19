"""Tests for scripts/publish_data.py: validating site JSON and syncing the data branch."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from publish_data import (
    DataError,
    commit_message,
    fixtures_message,
    has_real_changes,
    main,
    sync,
    sync_fixtures,
    validate,
    validate_fixtures,
)

REPO = Path(__file__).resolve().parents[2]
SCHEMAS = REPO / "schemas"
GOLDEN = REPO / "packages" / "gg-tracker-stats" / "tests" / "fixtures" / "expected"
DATA_README = REPO / "docs" / "data-branch" / "README.md"
FIXTURES_GOLDEN = GOLDEN.parent / "expected_fixtures" / "fixtures.json"


@pytest.fixture
def site(tmp_path: Path) -> Path:
    """A copy of the golden export: a real, schema-valid site directory."""
    return Path(shutil.copytree(GOLDEN, tmp_path / "site"))


def read(path: Path) -> dict[str, object]:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def write(path: Path, data: dict[str, object]) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def index(season: str, *leagues: tuple[str, int, str]) -> dict[str, object]:
    return {
        "season": season,
        "generated_at": "2026-12-14T06:17:00Z",
        "leagues": [
            {"code": c, "name": f"League {c}", "matches": m, "last_date": d} for c, m, d in leagues
        ],
    }


# --- validate --------------------------------------------------------------------------


def test_the_golden_export_is_valid(site: Path) -> None:
    assert validate(site, SCHEMAS) == []


def test_a_schema_violation_is_reported_with_its_place(site: Path) -> None:
    league = read(site / "leagues" / "E0.json")
    league["schema_version"] = 2
    write(site / "leagues" / "E0.json", league)
    problems = validate(site, SCHEMAS)
    assert len(problems) == 1
    assert problems[0].startswith("leagues/E0.json: schema_version:")


def test_a_missing_index_is_reported(tmp_path: Path) -> None:
    assert validate(tmp_path, SCHEMAS) == [f"{tmp_path / 'index.json'} is missing"]


def test_malformed_json_is_reported(site: Path) -> None:
    (site / "leagues" / "D1.json").write_text("{not json", encoding="utf-8")
    [problem] = validate(site, SCHEMAS)
    assert "D1.json" in problem


def test_files_and_index_must_agree(site: Path) -> None:
    shutil.copyfile(site / "leagues" / "E0.json", site / "leagues" / "XX.json")
    (site / "leagues" / "D1.json").unlink()
    assert validate(site, SCHEMAS) == [
        "index.json lists leagues/D1.json, which is missing",
        "leagues/XX.json is not listed in index.json",
    ]


def test_unexpected_files_are_rejected(site: Path) -> None:
    (site / "leagues" / "notes.txt").write_text("hi", encoding="utf-8")
    assert "leagues/notes.txt: unexpected file" in validate(site, SCHEMAS)


# --- change detection --------------------------------------------------------------------


@pytest.fixture
def published(site: Path, tmp_path: Path) -> Path:
    """A data-branch checkout already holding the site's data and README."""
    data = tmp_path / "data"
    data.mkdir()
    assert sync(site, data, DATA_README) is not None
    return data


def test_a_new_timestamp_alone_is_not_a_change(site: Path, published: Path) -> None:
    idx = read(site / "index.json")
    idx["generated_at"] = "2030-01-01T00:00:00Z"
    write(site / "index.json", idx)
    before = (published / "index.json").read_bytes()
    assert not has_real_changes(site, published, DATA_README)
    assert sync(site, published, DATA_README) is None
    assert (published / "index.json").read_bytes() == before


def test_a_changed_league_file_is_a_change(site: Path, published: Path) -> None:
    league = read(site / "leagues" / "I1.json")
    league["season"] = "changed"
    write(site / "leagues" / "I1.json", league)
    assert has_real_changes(site, published, DATA_README)


def test_a_changed_index_field_is_a_change(site: Path, published: Path) -> None:
    idx = read(site / "index.json")
    idx["season"] = "2099-00"
    write(site / "index.json", idx)
    assert has_real_changes(site, published, DATA_README)


def test_a_changed_readme_is_a_change(site: Path, published: Path, tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("new text\n", encoding="utf-8")
    assert has_real_changes(site, published, readme)


def test_an_empty_checkout_is_a_change(site: Path, tmp_path: Path) -> None:
    assert has_real_changes(site, tmp_path, DATA_README)


# --- sync ----------------------------------------------------------------------------------


def test_sync_copies_the_data_and_readme_and_drops_stale_files(site: Path, published: Path) -> None:
    (site / "leagues" / "D1.json").unlink()
    idx = read(site / "index.json")
    idx["season"] = "2099-00"
    write(site / "index.json", idx)
    assert sync(site, published, DATA_README) is not None
    assert not (published / "leagues" / "D1.json").exists()
    for name in ("index.json", "leagues/E0.json"):
        assert (published / name).read_bytes() == (site / name).read_bytes()
    assert (published / "README.md").read_bytes() == DATA_README.read_bytes()


def test_sync_leaves_other_files_alone(site: Path, published: Path) -> None:
    (published / ".gitattributes").write_text("* text=auto\n", encoding="utf-8")
    league = read(site / "leagues" / "E0.json")
    league["season"] = "changed"
    write(site / "leagues" / "E0.json", league)
    assert sync(site, published, DATA_README) is not None
    assert (published / ".gitattributes").is_file()


# --- commit messages -------------------------------------------------------------------------


def test_message_for_an_update_names_season_and_date_range() -> None:
    old = index("2026-27", ("E0", 140, "2026-12-06"), ("SP1", 151, "2026-12-07"))
    new = index("2026-27", ("E0", 150, "2026-12-14"), ("SP1", 160, "2026-12-15"))
    message = commit_message(new, old, "https://example.test/run/1")
    assert message.splitlines()[0] == "chore(data): 2026-27 results 2026-12-07 to 2026-12-15"
    assert "E0 League E0: 140 -> 150 matches, last 2026-12-06 -> 2026-12-14" in message
    lines = message.splitlines()
    assert "Workflow run: https://example.test/run/1" in lines
    assert lines[-1] == "Match data from football-data.co.uk (https://www.football-data.co.uk/)."


def test_message_for_the_first_publish() -> None:
    new = index("2026-27", ("E0", 140, "2026-12-06"))
    message = commit_message(new, None)
    assert message.startswith("chore(data): 2026-27 first publish, results through 2026-12-06\n")
    assert "E0 League E0: 140 matches, last 2026-12-06" in message
    assert "Workflow run" not in message


def test_message_for_a_new_season_does_not_compare_with_the_old_one() -> None:
    old = index("2025-26", ("E0", 380, "2026-05-24"))
    new = index("2026-27", ("E0", 10, "2026-08-16"))
    message = commit_message(new, old)
    assert message.startswith("chore(data): 2026-27 new season, results through 2026-08-16\n")
    assert "380" not in message


def test_message_when_dates_did_not_move() -> None:
    old = index("2026-27", ("E0", 140, "2026-12-06"))
    new = index("2026-27", ("E0", 140, "2026-12-06"))
    assert commit_message(new, old).startswith(
        "chore(data): 2026-27 refresh, results still through 2026-12-06\n"
    )


def test_message_rejects_an_index_without_leagues() -> None:
    with pytest.raises(DataError):
        commit_message({"season": "2026-27"}, None)


# --- CLI ---------------------------------------------------------------------------------------


def test_cli_validate(site: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate", str(site), "--schemas", str(SCHEMAS)]) == 0
    (site / "index.json").write_text("[]", encoding="utf-8")
    assert main(["validate", str(site), "--schemas", str(SCHEMAS)]) == 1
    assert "invalid:" in capsys.readouterr().err


def test_cli_sync_writes_the_message_only_on_change(
    site: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data, msg = tmp_path / "data", tmp_path / "msg.txt"
    data.mkdir()
    args = ["sync", str(site), str(data), "--readme", str(DATA_README), "--message-file", str(msg)]
    assert main(args) == 0
    assert msg.read_text(encoding="utf-8").startswith("chore(data): ")
    msg.unlink()
    assert main(args) == 0
    assert not msg.exists()
    assert "nothing to publish" in capsys.readouterr().out


# --- findings.json ------------------------------------------------------------------------

FINDINGS_GOLDEN = GOLDEN.parent / "expected_findings" / "findings.json"


@pytest.fixture
def site_with_findings(site: Path) -> Path:
    shutil.copyfile(FINDINGS_GOLDEN, site / "findings.json")
    return site


def test_findings_are_validated_against_their_own_schema(site_with_findings: Path) -> None:
    assert validate(site_with_findings, SCHEMAS) == []
    findings = read(site_with_findings / "findings.json")
    findings["rules"] = "none"
    write(site_with_findings / "findings.json", findings)
    problems = validate(site_with_findings, SCHEMAS)
    assert len(problems) == 1
    assert problems[0].startswith("findings.json: rules:")


def test_findings_need_no_entry_in_index(site_with_findings: Path) -> None:
    problems = validate(site_with_findings, SCHEMAS)
    assert not any("not listed" in p for p in problems)


def test_a_new_findings_timestamp_alone_is_not_a_change(
    site_with_findings: Path, tmp_path: Path
) -> None:
    published = Path(shutil.copytree(site_with_findings, tmp_path / "published"))
    shutil.copyfile(DATA_README, published / "README.md")
    findings = read(site_with_findings / "findings.json")
    findings["generated_at"] = "2027-01-01T06:17:00Z"
    write(site_with_findings / "findings.json", findings)
    assert not has_real_changes(site_with_findings, published, DATA_README)
    assert sync(site_with_findings, published, DATA_README) is None


def test_changed_findings_are_published_and_named_in_the_message(
    site_with_findings: Path, tmp_path: Path
) -> None:
    published = Path(shutil.copytree(site_with_findings, tmp_path / "published"))
    shutil.copyfile(DATA_README, published / "README.md")
    findings = read(site_with_findings / "findings.json")
    findings["seasons"] = ["2025-26", "2026-27"]
    write(site_with_findings / "findings.json", findings)
    message = sync(site_with_findings, published, DATA_README)
    assert message is not None
    assert "findings.json: updated (completed seasons)" in message
    assert read(published / "findings.json")["seasons"] == ["2025-26", "2026-27"]


def test_first_findings_are_added(site_with_findings: Path, site: Path, tmp_path: Path) -> None:
    published = Path(shutil.copytree(GOLDEN, tmp_path / "published"))
    shutil.copyfile(DATA_README, published / "README.md")
    message = sync(site_with_findings, published, DATA_README)
    assert message is not None
    assert "findings.json: added (completed seasons)" in message
    assert (published / "findings.json").is_file()


def test_sync_refuses_to_remove_published_findings(site: Path, tmp_path: Path) -> None:
    published = Path(shutil.copytree(GOLDEN, tmp_path / "published"))
    shutil.copyfile(FINDINGS_GOLDEN, published / "findings.json")
    with pytest.raises(DataError, match="refusing to remove"):
        sync(site, published, DATA_README)
    assert (published / "findings.json").is_file()


# --- matches files ------------------------------------------------------------------------


def test_matches_files_are_validated_against_their_own_schema(site: Path) -> None:
    matches = read(site / "matches" / "SP1.json")
    rows = matches["matches"]
    assert isinstance(rows, list)
    rows[0]["home"]["slug"] = "Not A Slug"
    write(site / "matches" / "SP1.json", matches)
    problems = validate(site, SCHEMAS)
    assert len(problems) == 1
    assert problems[0].startswith("matches/SP1.json: matches/0/home/slug:")


def test_matches_files_and_index_must_agree(site: Path) -> None:
    shutil.copyfile(site / "matches" / "E0.json", site / "matches" / "XX.json")
    (site / "matches" / "D1.json").unlink()
    assert validate(site, SCHEMAS) == [
        "index.json lists matches/D1.json, which is missing",
        "matches/XX.json is not listed in index.json",
    ]


def test_an_index_without_matches_files_is_still_valid(site: Path) -> None:
    idx = read(site / "index.json")
    leagues = idx["leagues"]
    assert isinstance(leagues, list)
    for entry in leagues:
        del entry["matches_file"]
    write(site / "index.json", idx)
    shutil.rmtree(site / "matches")
    assert validate(site, SCHEMAS) == []


def test_sync_publishes_matches_and_drops_stale_ones(site: Path, published: Path) -> None:
    assert (published / "matches" / "E0.json").read_bytes() == (
        site / "matches" / "E0.json"
    ).read_bytes()
    (site / "matches" / "D1.json").unlink()
    matches = read(site / "matches" / "E0.json")
    matches["season"] = "2099-00"
    write(site / "matches" / "E0.json", matches)
    assert sync(site, published, DATA_README) is not None
    assert not (published / "matches" / "D1.json").exists()
    assert read(published / "matches" / "E0.json")["season"] == "2099-00"


# --- fixtures.json: two writers on one branch ------------------------------------------


@pytest.fixture
def fixtures_site(tmp_path: Path) -> Path:
    """A fixtures build: site-data holding only fixtures.json, as update-fixtures.yml has."""
    out = tmp_path / "fixtures-site"
    out.mkdir()
    shutil.copyfile(FIXTURES_GOLDEN, out / "fixtures.json")
    return out


def snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()
    }


def test_a_results_sync_keeps_the_published_fixtures(site: Path, published: Path) -> None:
    shutil.copyfile(FIXTURES_GOLDEN, published / "fixtures.json")
    league = read(site / "leagues" / "E0.json")
    league["season"] = "changed"
    write(site / "leagues" / "E0.json", league)
    assert sync(site, published, DATA_README) is not None
    assert (published / "fixtures.json").read_bytes() == FIXTURES_GOLDEN.read_bytes()


def test_a_results_build_with_only_fixtures_changed_is_no_change(
    site: Path, published: Path
) -> None:
    shutil.copyfile(FIXTURES_GOLDEN, published / "fixtures.json")
    assert not has_real_changes(site, published, DATA_README)


def test_sync_fixtures_adds_only_fixtures_json(fixtures_site: Path, published: Path) -> None:
    before = snapshot(published)
    message = sync_fixtures(fixtures_site, published, DATA_README)
    assert message is not None
    after = snapshot(published)
    assert after.pop("fixtures.json") == FIXTURES_GOLDEN.read_bytes()
    assert after == before  # every results file, and the README, byte for byte


def test_sync_fixtures_ignores_a_new_timestamp(fixtures_site: Path, published: Path) -> None:
    assert sync_fixtures(fixtures_site, published, DATA_README) is not None
    fx = read(fixtures_site / "fixtures.json")
    fx["generated_at"] = "2026-12-19T13:00:00Z"
    write(fixtures_site / "fixtures.json", fx)
    before = (published / "fixtures.json").read_bytes()
    assert sync_fixtures(fixtures_site, published, DATA_README) is None
    assert (published / "fixtures.json").read_bytes() == before


def test_sync_fixtures_publishes_a_real_change(fixtures_site: Path, published: Path) -> None:
    assert sync_fixtures(fixtures_site, published, DATA_README) is not None
    fx = read(fixtures_site / "fixtures.json")
    competitions = fx["competitions"]
    assert isinstance(competitions, list)
    competitions[0]["fixtures"][0]["status"] = "postponed"
    write(fixtures_site / "fixtures.json", fx)
    assert sync_fixtures(fixtures_site, published, DATA_README) is not None
    assert read(published / "fixtures.json") == fx


def test_sync_fixtures_updates_the_readme(
    fixtures_site: Path, published: Path, tmp_path: Path
) -> None:
    assert sync_fixtures(fixtures_site, published, DATA_README) is not None
    readme = tmp_path / "README.md"
    readme.write_text("new text\n", encoding="utf-8")
    assert sync_fixtures(fixtures_site, published, readme) is not None
    assert (published / "README.md").read_text(encoding="utf-8") == "new text\n"


def test_sync_fixtures_refuses_a_branch_without_results(
    fixtures_site: Path, tmp_path: Path
) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(DataError, match=r"Run update-data\.yml first"):
        sync_fixtures(fixtures_site, empty, DATA_README)
    assert list(empty.iterdir()) == []


def test_sync_fixtures_needs_a_fixtures_file(site: Path, published: Path) -> None:
    with pytest.raises(DataError, match=r"fixtures\.json is missing"):
        sync_fixtures(site, published, DATA_README)


def test_fixtures_message_names_the_window_and_counts() -> None:
    message = fixtures_message(read(FIXTURES_GOLDEN), "https://example.test/run/1")
    assert message.splitlines() == [
        "chore(data): fixtures, weekend 2026-12-18 to 2026-12-21, 7 fixtures",
        "",
        "E0 Premier League: 4 fixtures",
        "SP1 La Liga: 2 fixtures",
        "I1 Serie A: 0 fixtures",
        "D1 Bundesliga: 1 fixtures",
        "",
        "Generated at 2026-12-19T12:00:00Z.",
        "Workflow run: https://example.test/run/1",
        "Upcoming fixtures from football-data.org (https://www.football-data.org/).",
    ]


def test_fixtures_message_uses_london_dates_in_summer() -> None:
    fx = read(FIXTURES_GOLDEN)
    fx["window"] = {
        "kind": "midweek",
        "start": "2027-04-05T23:00:00Z",  # Tue 6 Apr 00:00 BST
        "end": "2027-04-08T23:00:00Z",  # Fri 9 Apr 00:00 BST, excluded
        "timezone": "Europe/London",
    }
    subject = fixtures_message(fx).splitlines()[0]
    assert subject.startswith("chore(data): fixtures, midweek 2027-04-06 to 2027-04-08,")


def test_validate_fixtures(fixtures_site: Path, tmp_path: Path) -> None:
    assert validate_fixtures(fixtures_site, SCHEMAS) == []
    fx = read(fixtures_site / "fixtures.json")
    fx["window"] = {"kind": "fortnight"}
    write(fixtures_site / "fixtures.json", fx)
    problems = validate_fixtures(fixtures_site, SCHEMAS)
    assert problems and all(p.startswith("fixtures.json: window") for p in problems)
    assert validate_fixtures(tmp_path, SCHEMAS) == [f"{tmp_path / 'fixtures.json'} is missing"]


def test_cli_sync_fixtures_writes_the_message_only_on_change(
    fixtures_site: Path, published: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    message = tmp_path / "message.txt"
    args = ["sync-fixtures", str(fixtures_site), str(published)]
    args += ["--readme", str(DATA_README), "--message-file", str(message)]
    assert main(args) == 0
    assert message.read_text(encoding="utf-8").startswith("chore(data): fixtures, weekend")
    message.unlink()
    assert main(args) == 0
    assert not message.exists()
    assert "nothing to publish" in capsys.readouterr().out


def test_cli_validate_fixtures(
    fixtures_site: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["validate-fixtures", str(fixtures_site), "--schemas", str(SCHEMAS)]) == 0
    assert main(["validate-fixtures", str(tmp_path), "--schemas", str(SCHEMAS)]) == 1
    assert "is missing" in capsys.readouterr().err
