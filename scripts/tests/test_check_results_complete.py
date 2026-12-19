"""Tests for scripts/check_results_complete.py: every fixture of the ended window has a
result before results are published."""

from __future__ import annotations

import copy
import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest

from check_results_complete import STALE_AFTER, InputError, check, main

REPO = Path(__file__).resolve().parents[2]
GOLDEN_FIXTURES = REPO / "packages/gg-tracker-stats/tests/fixtures/expected_fixtures/fixtures.json"
GOLDEN: dict[str, Any] = json.loads(GOLDEN_FIXTURES.read_text(encoding="utf-8"))
# The golden window: weekend Fri 18 to Mon 21 Dec 2026, ending 2026-12-22T00:00Z.
TUESDAY = dt.datetime(2026, 12, 22, 6, 17, tzinfo=dt.UTC)


def fixtures() -> dict[str, Any]:
    return copy.deepcopy(GOLDEN)


def league_fixtures(doc: dict[str, Any], code: str) -> list[dict[str, Any]]:
    for comp in doc["competitions"]:
        if comp["code"] == code:
            result: list[dict[str, Any]] = comp["fixtures"]
            return result
    raise KeyError(code)


def match(home: str, away: str, date: str) -> dict[str, Any]:
    return {
        "date": date,
        "kickoff": "15:00",
        "matchday": 17,
        "home": {"slug": home, "name": home},
        "away": {"slug": away, "name": away},
        "home_goals": 1,
        "away_goals": 1,
        "is_gg": True,
    }


def write_site(root: Path, doc: dict[str, Any], *, skip: frozenset[str] = frozenset()) -> Path:
    """A site-data folder whose matches files hold a result for every fixture in `doc`
    (kick-off date in UTC, which is London's in December), except the home slugs in skip."""
    site = root / "site"
    (site / "matches").mkdir(parents=True)
    for comp in doc["competitions"]:
        if comp["kind"] != "league":
            continue
        played = [
            match(f["home"]["slug"], f["away"]["slug"], f["kickoff"][:10])
            for f in comp["fixtures"]
            if f["home"]["slug"] not in skip
        ]
        # An older meeting of another pair, to show only the window's dates count.
        played.append(match("arsenal", "chelsea", "2026-09-01"))
        body = {"schema_version": 1, "league": {"code": comp["code"]}, "matches": played}
        (site / "matches" / f"{comp['code']}.json").write_text(json.dumps(body), "utf-8")
    return site


# --- Outcomes ------------------------------------------------------------------------


def test_every_fixture_with_a_result_is_complete(tmp_path: Path) -> None:
    doc = fixtures()
    result = check(doc, write_site(tmp_path, doc), TUESDAY)
    assert result.status == "complete"
    # 7 golden fixtures, 1 postponed (Everton v Fulham).
    assert (
        result.message == "6 of 6 fixtures in weekend Fri 18 Dec to Mon 21 Dec 2026 have results."
    )
    assert result.notes == ["E0: 1 postponed, not checked"]


def test_a_missing_result_is_listed(tmp_path: Path) -> None:
    doc = fixtures()
    site = write_site(tmp_path, doc, skip=frozenset({"liverpool", "barcelona"}))
    result = check(doc, site, TUESDAY)
    assert result.status == "missing"
    assert [f.describe() for f in result.missing] == [
        "E0  Sat 19 Dec 2026 15:00 UTC  Liverpool vs Tottenham (liverpool v tottenham)",
        "SP1  Sat 19 Dec 2026 20:00 UTC  Barcelona vs Real Madrid (barcelona v real-madrid)",
    ]
    assert result.message.startswith("2 of 6 fixtures in weekend")


def test_the_same_pair_on_a_date_outside_the_window_does_not_count(tmp_path: Path) -> None:
    doc = fixtures()
    site = write_site(tmp_path, doc, skip=frozenset({"liverpool"}))
    body = json.loads((site / "matches/E0.json").read_text("utf-8"))
    body["matches"].append(match("liverpool", "tottenham", "2026-12-17"))  # Thursday
    body["matches"].append(match("liverpool", "tottenham", "2026-12-22"))  # Tuesday
    (site / "matches/E0.json").write_text(json.dumps(body), "utf-8")
    result = check(doc, site, TUESDAY)
    assert [f.home_slug for f in result.missing] == ["liverpool"]


def test_a_kickoff_moved_within_the_window_still_counts(tmp_path: Path) -> None:
    doc = fixtures()
    site = write_site(tmp_path, doc, skip=frozenset({"liverpool"}))
    body = json.loads((site / "matches/E0.json").read_text("utf-8"))
    body["matches"].append(match("liverpool", "tottenham", "2026-12-21"))  # Sat -> Mon
    (site / "matches/E0.json").write_text(json.dumps(body), "utf-8")
    assert check(doc, site, TUESDAY).status == "complete"


def test_a_postponed_fixture_is_not_required(tmp_path: Path) -> None:
    doc = fixtures()
    site = write_site(tmp_path, doc, skip=frozenset({"everton"}))  # the postponed one
    assert check(doc, site, TUESDAY).status == "complete"


def test_a_cup_is_skipped_with_a_note(tmp_path: Path) -> None:
    doc = fixtures()
    site = write_site(tmp_path, doc)
    doc["competitions"].append(
        {
            "code": "CL",
            "name": "Champions League",
            "kind": "cup",
            "fixtures": [copy.deepcopy(league_fixtures(doc, "E0")[0])],
        }
    )
    result = check(doc, site, TUESDAY)
    assert result.status == "complete"
    assert "CL: a cup, 1 fixtures not checked" in result.notes


def test_no_previous_file_is_skipped(tmp_path: Path) -> None:
    result = check(None, tmp_path, TUESDAY)
    assert result.status == "skipped"
    assert "first run" in result.message


def test_a_window_still_open_is_skipped(tmp_path: Path) -> None:
    sunday = dt.datetime(2026, 12, 20, 12, tzinfo=dt.UTC)
    result = check(fixtures(), tmp_path, sunday)
    assert result.status == "skipped"
    assert "hasn't ended yet" in result.message


def test_the_window_end_itself_is_checked(tmp_path: Path) -> None:
    doc = fixtures()
    site = write_site(tmp_path, doc)
    end = dt.datetime(2026, 12, 22, tzinfo=dt.UTC)
    assert check(doc, site, end).status == "complete"


def test_a_stale_window_is_skipped(tmp_path: Path) -> None:
    end = dt.datetime(2026, 12, 22, tzinfo=dt.UTC)
    doc = fixtures()
    assert check(doc, write_site(tmp_path, doc), end + STALE_AFTER).status == "complete"
    result = check(fixtures(), tmp_path, end + STALE_AFTER + dt.timedelta(seconds=1))
    assert result.status == "skipped"
    assert "fixtures publishing seems to have stopped" in result.message


def test_a_summer_window_uses_london_dates(tmp_path: Path) -> None:
    """In BST the weekend runs 23:00Z Thu to 23:00Z Mon; a Friday 23:30Z (Saturday
    00:30 London) match is dated Saturday in the CSVs and is inside the window."""
    doc = fixtures()
    doc["window"] = {
        "kind": "weekend",
        "start": "2027-04-01T23:00:00Z",
        "end": "2027-04-05T23:00:00Z",
        "timezone": "Europe/London",
    }
    for comp in doc["competitions"]:
        comp["fixtures"] = []
    league_fixtures(doc, "E0").append(
        {
            "kickoff": "2027-04-02T23:30:00Z",
            "status": "scheduled",
            "time_confirmed": True,
            "matchday": 31,
            "home": {"league": "E0", "slug": "arsenal", "name": "Arsenal"},
            "away": {"league": "E0", "slug": "everton", "name": "Everton"},
        }
    )
    site = tmp_path / "site"
    (site / "matches").mkdir(parents=True)
    body = {"schema_version": 1, "matches": [match("arsenal", "everton", "2027-04-03")]}
    (site / "matches/E0.json").write_text(json.dumps(body), "utf-8")
    tuesday = dt.datetime(2027, 4, 6, 6, 17, tzinfo=dt.UTC)
    assert check(doc, site, tuesday).status == "complete"


# --- Bad input -------------------------------------------------------------------------


def test_a_wrong_schema_version_fails_loudly(tmp_path: Path) -> None:
    doc = fixtures()
    doc["schema_version"] = 2
    with pytest.raises(InputError, match="schema_version 2"):
        check(doc, tmp_path, TUESDAY)


def test_a_missing_matches_file_fails_loudly(tmp_path: Path) -> None:
    doc = fixtures()
    site = write_site(tmp_path, doc)
    (site / "matches/SP1.json").unlink()
    with pytest.raises(InputError, match=r"matches/SP1\.json"):
        check(doc, site, TUESDAY)


# --- CLI ---------------------------------------------------------------------------------


def run(
    tmp_path: Path, doc: dict[str, Any] | None, site: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[int, str]:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    args = ["--site", str(site), "--now", "2026-12-22T06:17:00Z"]
    if doc is not None:
        path = tmp_path / "previous.json"
        path.write_text(json.dumps(doc), "utf-8")
        args += ["--fixtures", str(path)]
    code = main(args)
    return code, summary.read_text("utf-8") if summary.exists() else ""


def test_cli_fails_with_the_list_and_a_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = fixtures()
    site = write_site(tmp_path, doc, skip=frozenset({"liverpool"}))
    code, summary = run(tmp_path, doc, site, monkeypatch)
    assert code == 1
    err = capsys.readouterr().err
    assert "::error title=1 results missing::" in err
    assert "missing: E0  Sat 19 Dec 2026 15:00 UTC  Liverpool vs Tottenham" in err
    assert "- `E0  Sat 19 Dec 2026 15:00 UTC  Liverpool vs Tottenham" in summary
    assert "skip_completeness" in summary


def test_cli_passes_when_complete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = fixtures()
    code, summary = run(tmp_path, doc, write_site(tmp_path, doc), monkeypatch)
    assert code == 0
    assert "::notice title=Results completeness::6 of 6 fixtures" in capsys.readouterr().out
    assert "6 of 6 fixtures" in summary


def test_cli_skips_without_a_previous_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    site = tmp_path / "site"
    site.mkdir()
    code, _ = run(tmp_path, None, site, monkeypatch)
    assert code == 0
    assert "first run" in capsys.readouterr().out


def test_cli_returns_2_on_unreadable_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = fixtures()
    doc["competitions"] = "nope"
    code, _ = run(tmp_path, doc, tmp_path, monkeypatch)
    assert code == 2
    assert "no competitions list" in capsys.readouterr().err
