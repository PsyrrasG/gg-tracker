"""Fixture snapshots for the weekly-report tests: a data branch with two commits a week apart.

The current snapshot is the golden export (fixtures/expected, built from the
snapshot_2026-12-03 CSVs). The previous one is built from the same CSVs cut seven days
before the last match, so the week between them has real results, runs and droughts.
Both are committed to a throwaway git repository with fixed dates.
"""

from __future__ import annotations

import datetime as dt
import os
import shutil
import subprocess
from pathlib import Path

from gg_tracker_stats.export import export_site
from gg_tracker_stats.loader import load_matches
from gg_tracker_stats.models import League, Match

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "packages" / "gg-tracker-stats" / "tests" / "fixtures"
GOLDEN = FIXTURES / "expected"
CSVS = FIXTURES / "snapshot_2026-12-03"
SEASON = "2026-27"
CUT = dt.date(2026, 11, 26)
"""The previous snapshot has the matches up to this date."""
PREVIOUS_AT = dt.datetime(2026, 11, 27, 6, 17, tzinfo=dt.UTC)
CURRENT_AT = dt.datetime(2026, 12, 4, 6, 17, tzinfo=dt.UTC)
REPORT_AT = dt.datetime(2026, 12, 8, 7, 43, tzinfo=dt.UTC)
"""A Tuesday-morning report time: the previous commit is 11 days old, the current 4."""


def late_match(league: League = League.SP1) -> Match:
    """A match dated before the previous snapshot's last result: the one we pretend
    football-data.co.uk added late, after the previous snapshot was built."""
    played = [
        m for m in load_matches(CSVS / f"{league.value}.csv", league, SEASON) if m.date <= CUT
    ]
    last = max(m.date for m in played)
    return max((m for m in played if m.date < last), key=lambda m: (m.date, m.home_team))


def build_previous(out: Path, *, without: Match | None = None) -> Path:
    matches = {
        league: [
            m
            for m in load_matches(CSVS / f"{league.value}.csv", league, SEASON)
            if m.date <= CUT and m != without
        ]
        for league in League
    }
    export_site(matches, SEASON, out, PREVIOUS_AT)
    return out


def _commit(repo: Path, source: Path, when: dt.datetime, message: str) -> None:
    for item in repo.iterdir():
        if item.name != ".git":
            shutil.rmtree(item) if item.is_dir() else item.unlink()
    shutil.copytree(source, repo, dirs_exist_ok=True)
    stamp = when.isoformat()
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": stamp,
        "GIT_COMMITTER_DATE": stamp,
        "GIT_AUTHOR_NAME": "test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }
    for args in (["add", "-A"], ["commit", "-q", "--no-gpg-sign", "-m", message]):
        subprocess.run(["git", "-C", str(repo), *args], check=True, env=env)


def data_branch(
    tmp: Path,
    *,
    with_previous: bool = True,
    previous_matches: bool = True,
    late: Match | None = None,
) -> Path:
    """A git repo whose history is the previous snapshot, then the golden one.

    previous_matches=False leaves out the previous snapshot's matches/ folder, as in
    the first real data commits. `late` is left out of the previous snapshot, as if it
    had been added to the data after it was built."""
    repo = tmp / "data"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "data", str(repo)], check=True)
    if with_previous:
        previous = build_previous(tmp / "previous", without=late)
        if not previous_matches:
            shutil.rmtree(previous / "matches")
        _commit(repo, previous, PREVIOUS_AT, "previous")
    _commit(repo, GOLDEN, CURRENT_AT, "current")
    return repo
