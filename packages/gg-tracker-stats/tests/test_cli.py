"""Tests for the gg-tracker CLI. No network: HTTP goes through httpx.MockTransport."""

import json
import shutil
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest
import typer
from typer.testing import CliRunner

from gg_tracker_stats import cli
from gg_tracker_stats.backtest import BacktestResult, Rule, run_backtest
from gg_tracker_stats.export import schema_documents
from gg_tracker_stats.loader import load_matches
from gg_tracker_stats.models import League

TESTS = Path(__file__).parent
SNAPSHOT = TESTS / "fixtures" / "snapshot_2026-12-03"
EXPECTED = TESTS / "fixtures" / "expected"
EXAMPLES = Path(__file__).resolve().parents[3] / "docs" / "examples"
SEASON_AVERAGES = EXAMPLES / "rule-season-averages.json"
AFTER_A_BLANK = EXAMPLES / "rule-after-a-blank.json"

CSV = b"Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG\r\nE0,01/08/2026,15:00,A,B,1,1\r\n"

runner = CliRunner()

# The real seams, saved before the autouse fixture patches them.
REAL_TODAY, REAL_NOW, REAL_HTTP_CLIENT = cli._today, cli._now, cli._http_client


@pytest.fixture(autouse=True)
def no_waiting_and_fixed_clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    sleeps: list[float] = []
    monkeypatch.setattr(cli, "_sleep", sleeps.append)
    monkeypatch.setattr(cli, "_today", lambda: date(2026, 12, 9))
    monkeypatch.setattr(cli, "_now", lambda: datetime(2026, 12, 8, tzinfo=UTC))
    return sleeps


@pytest.fixture
def snapshot_data(tmp_path: Path) -> Path:
    """The 2026-12-03 snapshot laid out as a data dir for season 2627."""
    data = tmp_path / "data"
    shutil.copytree(SNAPSHOT, data / "2627", ignore=shutil.ignore_patterns("*.md"))
    return data


def mock_http(monkeypatch: pytest.MonkeyPatch, missing: frozenset[str] = frozenset()) -> list[str]:
    """Serve CSV for every URL except paths ending in one of `missing` (404)."""
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path)
        if any(request.url.path.endswith(name) for name in missing):
            return httpx.Response(404)
        return httpx.Response(200, content=CSV)

    monkeypatch.setattr(
        cli, "_http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler))
    )
    return requested


# --- Helpers --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("today", "code"),
    [
        (date(2026, 12, 9), "2627"),
        (date(2027, 1, 1), "2627"),
        (date(2027, 6, 30), "2627"),
        (date(2027, 7, 1), "2728"),
        (date(1999, 8, 1), "9900"),
    ],
)
def test_current_season_code_turns_over_on_1_july(today: date, code: str) -> None:
    assert cli.current_season_code(today) == code


def test_parse_seasons() -> None:
    assert cli.parse_seasons("2627") == ["2627"]
    assert cli.parse_seasons("1011-1314") == ["1011", "1112", "1213", "1314"]
    assert cli.parse_seasons(" 9900-0001 ") == ["9900", "0001"]
    assert len(cli.parse_seasons("1011-2526")) == 16


@pytest.mark.parametrize("text", ["26", "2628", "26-27", "2526-1011", "1011-", "abcd", ""])
def test_parse_seasons_rejects_bad_input(text: str) -> None:
    with pytest.raises(typer.BadParameter):
        cli.parse_seasons(text)


def test_season_name() -> None:
    assert cli.season_name("1011") == "2010-11"
    assert cli.season_name("2627") == "2026-27"
    assert cli.season_name("9394") == "1993-94"  # football-data starts in 1993-94
    assert cli.season_name("9900") == "1999-00"


def test_help_lists_every_command() -> None:
    result = runner.invoke(cli.app, ["--help"])
    assert result.exit_code == 0
    for command in ("fetch", "build", "backtest", "schemas", "fixtures"):
        assert command in result.output


def test_no_arguments_shows_help() -> None:
    result = runner.invoke(cli.app, [])
    assert "fetch" in result.output
    assert "Usage" in result.output


# --- fetch ----------------------------------------------------------------------


def test_fetch_range_and_leagues(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, no_waiting_and_fixed_clock: list[float]
) -> None:
    requested = mock_http(monkeypatch)
    result = runner.invoke(
        cli.app,
        [
            "fetch",
            "--seasons",
            "2425-2526",
            "--league",
            "E0",
            "--league",
            "D1",
            "--data-dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert requested == [
        "/mmz4281/2425/E0.csv",
        "/mmz4281/2425/D1.csv",
        "/mmz4281/2526/E0.csv",
        "/mmz4281/2526/D1.csv",
    ]
    assert (tmp_path / "2526" / "D1.csv").read_bytes() == CSV
    assert "2425 E0 downloaded" in result.output
    assert "4 files: 4 downloaded, 0 not modified, 0 failed" in result.output
    assert no_waiting_and_fixed_clock  # polite pauses happened, without real waiting


def test_fetch_defaults_to_current_season_and_all_leagues(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    requested = mock_http(monkeypatch)
    result = runner.invoke(cli.app, ["fetch", "--data-dir", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert requested == [f"/mmz4281/2627/{lg.value}.csv" for lg in League]


def test_fetch_failure_exits_1(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    mock_http(monkeypatch, missing=frozenset({"SP1.csv"}))
    result = runner.invoke(cli.app, ["fetch", "--data-dir", str(tmp_path)])
    assert result.exit_code == 1
    assert "2627 SP1 failed: HTTP 404" in result.output
    assert "4 files: 3 downloaded, 0 not modified, 1 failed" in result.output


def test_fetch_rejects_bad_season_and_league(tmp_path: Path) -> None:
    bad_season = runner.invoke(cli.app, ["fetch", "--seasons", "2628"])
    assert bad_season.exit_code == 2
    assert "consecutive" in bad_season.output
    bad_league = runner.invoke(cli.app, ["fetch", "--league", "XX"])
    assert bad_league.exit_code == 2


# --- build ----------------------------------------------------------------------


def test_build_matches_the_golden_files(snapshot_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "site"
    result = runner.invoke(
        cli.app, ["build", "--season", "2627", "--data-dir", str(snapshot_data), "--out", str(out)]
    )
    assert result.exit_code == 0, result.output
    for expected in EXPECTED.rglob("*.json"):
        name = expected.relative_to(EXPECTED)
        assert (out / name).read_bytes() == expected.read_bytes(), name
    assert "E0 Premier League: 130 matches" in result.output
    assert "Wrote 9 files" in result.output


def test_build_defaults_to_current_season(snapshot_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "site"
    result = runner.invoke(cli.app, ["build", "--data-dir", str(snapshot_data), "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert json.loads((out / "index.json").read_text())["season"] == "2026-27"


def test_build_missing_data_explains_how_to_fetch(tmp_path: Path) -> None:
    result = runner.invoke(cli.app, ["build", "--season", "2526", "--data-dir", str(tmp_path)])
    assert result.exit_code == 1
    assert "E0.csv" in result.output
    assert "gg-tracker fetch --seasons 2526" in result.output


def test_build_bad_csv_names_file_and_line(snapshot_data: Path, tmp_path: Path) -> None:
    bad = snapshot_data / "2627" / "I1.csv"
    lines = bad.read_text(encoding="utf-8-sig").splitlines()
    lines[2] = lines[2].replace(",", ",x", 5)
    bad.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = runner.invoke(
        cli.app, ["build", "--data-dir", str(snapshot_data), "--out", str(tmp_path / "o")]
    )
    assert result.exit_code == 1
    assert "I1.csv, line 3" in result.output


# --- backtest -------------------------------------------------------------------


def backtest_args(data: Path, *extra: str, rule: Path = SEASON_AVERAGES) -> list[str]:
    return ["backtest", "--rule", str(rule), "--seasons", "2627", "--data-dir", str(data), *extra]


def test_example_rules_are_valid() -> None:
    for path in (SEASON_AVERAGES, AFTER_A_BLANK):
        Rule.model_validate_json(path.read_text(encoding="utf-8"))


def test_backtest_text_summary(snapshot_data: Path) -> None:
    result = runner.invoke(cli.app, backtest_args(snapshot_data))
    assert result.exit_code == 0, result.output
    out = result.output
    for word in ("eligible", "selected", "hit rate", "Wilson 95%", "baseline", "break-even"):
        assert word in out
    for row in ("All", "E0", "SP1", "I1", "D1", "2026-27"):
        assert row in out
    assert "BeGambleAware" in out
    assert "not betting advice" in out
    assert " due" not in out.lower()


def test_backtest_json_equals_the_library(snapshot_data: Path) -> None:
    result = runner.invoke(cli.app, backtest_args(snapshot_data, "--json"))
    assert result.exit_code == 0, result.output
    parsed = BacktestResult.model_validate_json(result.stdout)
    rule = Rule.model_validate_json(SEASON_AVERAGES.read_text(encoding="utf-8"))
    seasons = [load_matches(SNAPSHOT / f"{lg.value}.csv", lg, "2026-27") for lg in League]
    assert parsed == run_backtest(seasons, rule)


def test_backtest_accepts_both_example_rules(snapshot_data: Path) -> None:
    for rule in (SEASON_AVERAGES, AFTER_A_BLANK):
        result = runner.invoke(cli.app, backtest_args(snapshot_data, "--json", rule=rule))
        assert result.exit_code == 0, result.output


def test_backtest_defaults_to_completed_seasons(tmp_path: Path) -> None:
    result = runner.invoke(
        cli.app, ["backtest", "--rule", str(SEASON_AVERAGES), "--data-dir", str(tmp_path)]
    )
    assert result.exit_code == 1
    assert "gg-tracker fetch --seasons 1011-2526" in result.output


def test_backtest_rejects_bad_rules(snapshot_data: Path, tmp_path: Path) -> None:
    missing = runner.invoke(cli.app, backtest_args(snapshot_data, rule=tmp_path / "nope.json"))
    assert missing.exit_code == 1
    assert "nope.json" in missing.output

    invalid = tmp_path / "bad.json"
    invalid.write_text('{"home": {"gf_per_match_min": 1.5}}', encoding="utf-8")
    bad = runner.invoke(cli.app, backtest_args(snapshot_data, rule=invalid))
    assert bad.exit_code == 1
    assert "invalid rule" in bad.output
    assert "gf_per_match_min" in bad.output


# --- schemas --------------------------------------------------------------------


def test_schemas_writes_the_documents(tmp_path: Path) -> None:
    result = runner.invoke(cli.app, ["schemas", "--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    for name, text in schema_documents().items():
        assert (tmp_path / name).read_text(encoding="utf-8") == text
        assert name in result.output


def test_real_seams_use_the_clock_and_a_plain_client() -> None:
    assert isinstance(REAL_TODAY(), date)
    assert REAL_NOW().tzinfo is UTC
    with REAL_HTTP_CLIENT() as client:
        assert isinstance(client, httpx.Client)


def test_build_takes_one_season_not_a_range(tmp_path: Path) -> None:
    result = runner.invoke(cli.app, ["build", "--season", "2526-2627", "--data-dir", str(tmp_path)])
    assert result.exit_code == 2
    assert "one season" in result.output


# --- findings.json and completed seasons --------------------------------------------


def test_build_without_history_notes_that_findings_were_skipped(
    snapshot_data: Path, tmp_path: Path
) -> None:
    out = tmp_path / "site"
    result = runner.invoke(
        cli.app, ["build", "--season", "2627", "--data-dir", str(snapshot_data), "--out", str(out)]
    )
    assert result.exit_code == 0, result.output
    assert not (out / "findings.json").exists()
    assert "findings.json not written: 64 historical CSV(s) missing" in result.output
    assert "gg-tracker fetch --seasons 1011-2526 --missing-only" in result.output


def test_build_require_findings_fails_without_history(snapshot_data: Path, tmp_path: Path) -> None:
    result = runner.invoke(
        cli.app,
        [
            "build",
            "--season",
            "2627",
            "--data-dir",
            str(snapshot_data),
            "--out",
            str(tmp_path / "o"),
            "--require-findings",
        ],
    )
    assert result.exit_code == 1
    assert "findings.json not written" in result.output


def test_build_writes_findings_from_completed_seasons(tmp_path: Path) -> None:
    # Season 1112 has one completed season before it (1011); use the snapshot for both.
    data = tmp_path / "data"
    for code in ("1011", "1112"):
        shutil.copytree(SNAPSHOT, data / code, ignore=shutil.ignore_patterns("*.md"))
    out = tmp_path / "site"
    result = runner.invoke(
        cli.app,
        [
            "build",
            "--season",
            "1112",
            "--data-dir",
            str(data),
            "--out",
            str(out),
            "--require-findings",
        ],
    )
    assert result.exit_code == 0, result.output
    written = json.loads((out / "findings.json").read_text(encoding="utf-8"))
    assert written["seasons"] == ["2010-11"]
    assert written["generated_at"] == "2026-12-08T00:00:00Z"
    assert "findings.json: 1 completed seasons (1011-1011)" in result.output
    assert "Wrote 10 files" in result.output


@pytest.mark.parametrize(
    ("args", "expected"),
    [([], "1011-2526"), (["--season", "1112"], "1011-1011"), (["--season", "2728"], "1011-2627")],
)
def test_completed_seasons_prints_the_findings_range(args: list[str], expected: str) -> None:
    result = runner.invoke(cli.app, ["completed-seasons", *args])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == expected


def test_completed_seasons_needs_one_before_the_season() -> None:
    result = runner.invoke(cli.app, ["completed-seasons", "--season", "1011"])
    assert result.exit_code == 1
    assert "no completed season" in result.output


def test_fetch_missing_only_skips_cached_files_without_requests_or_pauses(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, no_waiting_and_fixed_clock: list[float]
) -> None:
    for code in ("1011", "1112"):
        (tmp_path / code).mkdir()
        for lg in League:
            (tmp_path / code / f"{lg.value}.csv").write_bytes(CSV)
    (tmp_path / "1112" / "D1.csv").unlink()
    requested = mock_http(monkeypatch)
    result = runner.invoke(
        cli.app, ["fetch", "--seasons", "1011-1112", "--missing-only", "--data-dir", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    assert requested == ["/mmz4281/1112/D1.csv"]
    assert "1011 E0 cached" in result.output
    assert "1112 D1 downloaded" in result.output
    assert "8 files: 1 downloaded, 0 not modified, 7 cached, 0 failed" in result.output
    # The first request needs no pause: nothing was requested before it.
    assert no_waiting_and_fixed_clock == []


def test_version_prints_the_distribution_version() -> None:
    from importlib.metadata import version

    result = runner.invoke(cli.app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == f"gg-tracker-stats {version('gg-tracker-stats')}"
