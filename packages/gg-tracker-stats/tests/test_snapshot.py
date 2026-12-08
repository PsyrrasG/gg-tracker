"""The 2026-12-03 snapshot of real football-data.co.uk CSVs loads and stays frozen."""

from datetime import date
from pathlib import Path

import pytest

from gg_tracker_stats.loader import load_matches
from gg_tracker_stats.models import League

SNAPSHOT = Path(__file__).parent / "fixtures" / "snapshot_2026-12-03"
CUTOFF = date(2026, 12, 3)
EXPECTED_MATCHES = {League.E0: 130, League.SP1: 141, League.I1: 130, League.D1: 99}


@pytest.mark.parametrize("league", list(League))
def test_snapshot_loads_with_expected_match_count(league: League) -> None:
    matches = load_matches(SNAPSHOT / f"{league.value}.csv", league, "2026-27")
    assert len(matches) == EXPECTED_MATCHES[league]


@pytest.mark.parametrize("league", list(League))
def test_snapshot_has_no_match_after_cutoff(league: League) -> None:
    matches = load_matches(SNAPSHOT / f"{league.value}.csv", league, "2026-27")
    assert max(m.date for m in matches) <= CUTOFF


def test_snapshot_readme_credits_the_source() -> None:
    readme = (SNAPSHOT / "README.md").read_text(encoding="utf-8")
    # The full credit link, not a bare hostname: a bare `"host" in text` check is the
    # pattern CodeQL flags as incomplete URL sanitization (py/incomplete-url-substring-...).
    assert "[football-data.co.uk](https://www.football-data.co.uk/)" in readme
    assert "BeGambleAware" in readme
