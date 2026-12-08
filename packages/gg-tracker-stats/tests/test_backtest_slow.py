"""Optional: reproduce the earlier backtest on 16 real seasons of all four leagues.

Skipped unless pytest is given --run-slow, so CI never runs it. The first run downloads
64 CSVs from football-data.co.uk (https://www.football-data.co.uk/) into the gitignored
data/raw/ cache, politely (see fetch.py). Later runs send conditional requests and
mostly get 304 Not Modified.
"""

from pathlib import Path

import pytest

from gg_tracker_stats.backtest import Rule, SideRule, run_backtest
from gg_tracker_stats.fetch import FetchStatus, fetch_season
from gg_tracker_stats.loader import load_matches
from gg_tracker_stats.models import League, Match

REPO_ROOT = Path(__file__).resolve().parents[3]
CACHE = REPO_ROOT / "data" / "raw"
SEASON_CODES = [f"{y % 100:02d}{(y + 1) % 100:02d}" for y in range(2010, 2026)]  # 1011..2526


def season_name(code: str) -> str:
    """Football-data's "1011" -> our "2010-11"."""
    return f"20{code[:2]}-{code[2:]}"


@pytest.fixture(scope="module")
def history() -> list[list[Match]]:
    seasons: list[list[Match]] = []
    for code in SEASON_CODES:
        for result in fetch_season(code, dest_dir=CACHE):
            assert result.status is not FetchStatus.FAILED, result.error
            seasons.append(load_matches(result.path, result.league, season_name(code)))
    return seasons


@pytest.mark.slow
def test_seasons_cover_every_league_and_year(history: list[list[Match]]) -> None:
    assert len(SEASON_CODES) == 16
    assert len(history) == 16 * len(League)


@pytest.mark.slow
def test_baseline_gg_rate_reproduces(history: list[list[Match]]) -> None:
    s = run_backtest(history, Rule()).overall
    print(f"baseline: {s.baseline_rate:.4f} on {s.eligible} eligible matches")
    assert s.baseline_rate == pytest.approx(0.534, abs=0.01)
    assert s.eligible == pytest.approx(20_000, rel=0.05)


@pytest.mark.slow
def test_season_average_rule_reproduces(history: list[list[Match]]) -> None:
    side = SideRule(gf_per_match_above=1.5, ga_per_match_above=0.5)
    s = run_backtest(history, Rule(home=side, away=side)).overall
    print(f"both > 1.5 GF and > 0.5 GA: {s.hit_rate} on {s.selected} matches")
    assert s.hit_rate == pytest.approx(0.598, abs=0.01)
    assert s.selected == pytest.approx(2_100, rel=0.05)
