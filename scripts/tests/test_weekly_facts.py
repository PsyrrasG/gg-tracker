"""Tests for scripts/weekly_facts.py: the facts the weekly report is written from.

The golden facts.json is regenerated with UPDATE_GOLDEN=1 uv run pytest
scripts/tests/test_weekly_facts.py; review the diff before committing it.
"""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

import pytest

from gg_tracker_stats.export import LeagueFile, MatchesFile, Run, VenueStats
from gg_tracker_stats.stats.team import Outcome
from weekly_facts import (
    DROUGHT_MIN,
    RUN_MIN,
    Commit,
    FactsFile,
    _droughts,
    _run_change,
    choose_previous,
    iso_week,
    main,
    new_by_team_counts,
)
from weekly_snapshots import CURRENT_AT, PREVIOUS_AT, REPORT_AT, data_branch, late_match

GOLDEN_FACTS = Path(__file__).parent / "fixtures" / "weekly" / "facts.json"
GOLDEN_LEAGUES = (
    Path(__file__).resolve().parents[2]
    / "packages/gg-tracker-stats/tests/fixtures/expected/leagues"
)


@pytest.fixture(scope="module")
def facts_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp = tmp_path_factory.mktemp("weekly")
    out = tmp / "facts.json"
    assert (
        main(["--data", str(data_branch(tmp)), "--out", str(out), "--now", REPORT_AT.isoformat()])
        == 0
    )
    return out


@pytest.fixture(scope="module")
def facts(facts_path: Path) -> FactsFile:
    return FactsFile.model_validate_json(facts_path.read_text(encoding="utf-8"))


# --- Golden ------------------------------------------------------------------------------


def test_matches_golden_facts(facts_path: Path) -> None:
    text = facts_path.read_text(encoding="utf-8")
    if os.environ.get("UPDATE_GOLDEN"):
        GOLDEN_FACTS.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN_FACTS.write_text(text, encoding="utf-8")
    assert text == GOLDEN_FACTS.read_text(encoding="utf-8")


# --- Invariants against the snapshots ------------------------------------------------------


def _golden_league(code: str) -> LeagueFile:
    return LeagueFile.model_validate_json((GOLDEN_LEAGUES / f"{code}.json").read_text("utf-8"))


def test_window_is_the_two_commits(facts: FactsFile) -> None:
    assert facts.week == "2026-W50"
    assert facts.window.fallback is False
    assert facts.window.previous.committed_at == PREVIOUS_AT
    assert facts.window.current.committed_at == CURRENT_AT


def test_new_results_are_the_week_after_the_cut(facts: FactsFile) -> None:
    for league in facts.leagues:
        assert league.new_results == len(league.results) > 0
        assert all(r.date > dt.date(2026, 11, 26) for r in league.results)
        assert league.previous_results_through is not None
        assert league.previous_results_through <= dt.date(2026, 11, 26)
        assert league.matches_played == _golden_league(league.code).overview.matches
    assert facts.new_results == sum(league.new_results for league in facts.leagues) == 51


def test_league_changes_add_up(facts: FactsFile) -> None:
    for league in facts.leagues:
        for change, digits in (
            (league.gg_pct, 1),
            (league.goals_per_match, 2),
            (league.over25_pct, 1),
        ):
            assert change.previous is not None and change.change is not None
            assert change.change == round(change.current - change.previous, digits)
        assert league.gg_pct.current == round(_golden_league(league.code).overview.gg_pct, 1)


def test_runs_and_droughts_match_the_current_snapshot(facts: FactsFile) -> None:
    for league in facts.leagues:
        teams = {t.team: t.all for t in _golden_league(league.code).teams}
        for run in league.runs:
            current = teams[run.team].current_run
            assert current is not None and (current.kind, current.length) == (run.kind, run.length)
            assert run.length >= RUN_MIN or (run.ended_length or 0) >= RUN_MIN
        for drought in league.droughts:
            streak = teams[drought.team]
            now = streak.no_score_streak if drought.kind == "no_score" else streak.no_concede_streak
            assert now == drought.length
            assert max(drought.length, drought.previous_length) >= DROUGHT_MIN
        assert league.teams == sorted(teams)


def test_matchdays_are_the_ones_with_new_results(facts: FactsFile) -> None:
    for league in facts.leagues:
        assert [d.matchday for d in league.matchdays] == sorted(
            {r.matchday for r in league.results}
        )


def test_some_of_each_kind_of_change_is_covered(facts: FactsFile) -> None:
    """The fixture week exercises every branch, so the golden file means something."""
    runs = [r for league in facts.leagues for r in league.runs]
    droughts = [d for league in facts.leagues for d in league.droughts]
    assert {r.status for r in runs} == {"extended", "started"}
    # No drought ended in the fixture week; test_droughts_ongoing_and_ended covers that.
    assert {d.status for d in droughts} == {"ongoing"}
    assert {d.kind for d in droughts} == {"no_score", "no_concede"}


# --- Choosing the previous snapshot ---------------------------------------------------------


def _commit(day: int) -> Commit:
    return Commit(sha=f"{day:040d}", when=dt.datetime(2026, 12, day, 6, 17, tzinfo=dt.UTC))


def test_choose_previous_takes_the_newest_week_old_commit() -> None:
    commits = [_commit(15), _commit(12), _commit(9), _commit(8), _commit(5)]
    now = dt.datetime(2026, 12, 15, 7, 43, tzinfo=dt.UTC)
    assert choose_previous(commits, now) == (_commit(9), False)


def test_choose_previous_counts_six_days_exactly() -> None:
    now = dt.datetime(2026, 12, 15, 6, 17, tzinfo=dt.UTC)
    assert choose_previous([_commit(15), _commit(9)], now) == (_commit(9), False)


def test_choose_previous_falls_back_to_the_oldest() -> None:
    now = dt.datetime(2026, 12, 11, 7, 43, tzinfo=dt.UTC)
    assert choose_previous([_commit(10), _commit(9)], now) == (_commit(9), True)


def test_iso_week_uses_the_iso_year() -> None:
    assert iso_week(dt.datetime(2027, 1, 1, tzinfo=dt.UTC)) == "2026-W53"
    assert iso_week(dt.datetime(2026, 12, 8, tzinfo=dt.UTC)) == "2026-W50"


# --- Edge cases ------------------------------------------------------------------------------


def test_single_commit_compares_with_itself(tmp_path: Path) -> None:
    out = tmp_path / "facts.json"
    repo = data_branch(tmp_path, with_previous=False)
    assert main(["--data", str(repo), "--out", str(out), "--now", REPORT_AT.isoformat()]) == 0
    facts = FactsFile.model_validate_json(out.read_text(encoding="utf-8"))
    assert facts.window.fallback is True
    assert all(league.new_results == 0 and not league.runs for league in facts.leagues)
    assert all(league.gg_pct.change == 0 for league in facts.leagues)


def test_missing_previous_matches_file_uses_dates(tmp_path: Path, facts: FactsFile) -> None:
    """The first data commits had no matches/*.json: new results are those after last_date."""
    repo = data_branch(tmp_path, previous_matches=False)
    out = tmp_path / "facts.json"
    assert main(["--data", str(repo), "--out", str(out), "--now", REPORT_AT.isoformat()]) == 0
    by_date = FactsFile.model_validate_json(out.read_text(encoding="utf-8"))
    assert [lg.results for lg in by_date.leagues] == [lg.results for lg in facts.leagues]


@pytest.mark.parametrize("previous_matches", [True, False])
def test_a_result_added_late_is_still_new(tmp_path: Path, previous_matches: bool) -> None:
    """Found in the first dry run: a La Liga match dated before the previous snapshot's
    last result appeared between snapshots. With no previous matches file, a date cut-off
    missed it; counting each team's matches finds it."""
    late = late_match()
    repo = data_branch(tmp_path, previous_matches=previous_matches, late=late)
    out = tmp_path / "facts.json"
    assert main(["--data", str(repo), "--out", str(out), "--now", REPORT_AT.isoformat()]) == 0
    facts = FactsFile.model_validate_json(out.read_text(encoding="utf-8"))
    la_liga = next(league for league in facts.leagues if league.code == "SP1")
    assert la_liga.results_listed
    assert la_liga.previous_results_through is not None
    assert late.date < la_liga.previous_results_through
    assert (late.date, late.home_team, late.away_team) in {
        (r.date, r.home, r.away) for r in la_liga.results
    }
    previous = la_liga.previous_matches_played or 0
    assert la_liga.new_results == len(la_liga.results) == la_liga.matches_played - previous


def test_counts_that_dont_add_up_are_not_listed() -> None:
    """If per-team counts can't be matched to results, list none rather than guess."""
    league = _golden_league("E0")
    matches = MatchesFile.model_validate_json(
        (GOLDEN_LEAGUES.parent / "matches" / "E0.json").read_text("utf-8")
    )
    teams = []
    for team in league.teams:
        if team.team == "Arsenal":
            fewer = team.all.model_copy(update={"matches": team.all.matches - 1})
            team = team.model_copy(update={"all": fewer})
        teams.append(team)
    before = league.model_copy(update={"teams": teams})
    # Only Arsenal "played" one more match: no match has two teams that each owe one.
    assert new_by_team_counts(before, league, matches) is None


def test_needs_a_timezone(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = data_branch(tmp_path, with_previous=False)
    assert (
        main(["--data", str(repo), "--out", str(tmp_path / "f.json"), "--now", "2026-12-08T07:43"])
        == 1
    )
    assert "timezone" in capsys.readouterr().err


def test_writes_the_week_to_github_output(tmp_path: Path) -> None:
    repo = data_branch(tmp_path, with_previous=False)
    output = tmp_path / "gh-output"
    main(
        [
            "--data",
            str(repo),
            "--out",
            str(tmp_path / "f.json"),
            "--now",
            REPORT_AT.isoformat(),
            "--github-output",
            str(output),
        ]
    )
    assert output.read_text(encoding="utf-8") == "week=2026-W50\n"


# --- Run and drought rules (pure) -------------------------------------------------------------


def _venue(
    matches: int, run: tuple[Outcome, int] | None, no_score: int = 0, no_concede: int = 0
) -> VenueStats:
    return VenueStats(
        matches=matches,
        gg=0,
        ng=0,
        goals_for=0,
        goals_against=0,
        goals_for_per_match=None,
        goals_against_per_match=None,
        gg_pct=None,
        current_run=None if run is None else Run(kind=run[0], length=run[1]),
        last5=[],
        no_score_streak=no_score,
        no_concede_streak=no_concede,
    )


def test_run_that_went_on_is_extended() -> None:
    change = _run_change("A", _venue(10, (Outcome.GG, 2)), _venue(12, (Outcome.GG, 4)))
    assert change is not None
    assert (change.status, change.length, change.previous_length) == ("extended", 4, 2)


def test_run_that_broke_and_restarted_with_the_same_kind_is_new() -> None:
    # GG x5, then this week NG, GG: the GG run of 5 ended and a GG run of 1 began.
    change = _run_change("A", _venue(10, (Outcome.GG, 5)), _venue(12, (Outcome.GG, 1)))
    assert change is not None
    assert (change.status, change.kind, change.length) == ("started", Outcome.GG, 1)
    assert (change.ended_kind, change.ended_length) == (Outcome.GG, 5)


def test_short_runs_are_left_out() -> None:
    assert _run_change("A", _venue(10, (Outcome.GG, 1)), _venue(11, (Outcome.GG, 2))) is None
    assert _run_change("A", _venue(10, (Outcome.NG, 2)), _venue(11, (Outcome.GG, 1))) is None


def test_long_run_ending_is_kept_even_if_the_new_one_is_short() -> None:
    change = _run_change("A", _venue(10, (Outcome.NG, RUN_MIN)), _venue(11, (Outcome.GG, 1)))
    assert change is not None and change.ended_length == RUN_MIN


def test_droughts_ongoing_and_ended() -> None:
    found = _droughts("A", _venue(10, None, no_score=2, no_concede=4), _venue(11, None, 3, 0))
    assert [(d.kind, d.status, d.length, d.previous_length) for d in found] == [
        ("no_score", "ongoing", 3, 2),
        ("no_concede", "ended", 0, 4),
    ]
