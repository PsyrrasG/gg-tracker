"""Tests for gg_tracker_stats.findings and findings.json, on a hand-worked season,
the frozen 2026-12-03 snapshot (golden file) and generated seasons."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gg_tracker_stats import findings as findings_module
from gg_tracker_stats.backtest import Rule
from gg_tracker_stats.export import findings_file, render
from gg_tracker_stats.findings import (
    NG_RUN_BUCKETS,
    STREAK_BUCKETS,
    Bucket,
    RateTable,
    findings,
    team_rates,
)
from gg_tracker_stats.loader import load_matches
from gg_tracker_stats.models import League, Match
from gg_tracker_stats.rules import AFTER_A_BLANK, BASELINE, SEASON_AVERAGES

TESTS = Path(__file__).parent
SNAPSHOT = TESTS / "fixtures" / "snapshot_2026-12-03"
GOLDEN = TESTS / "fixtures" / "expected_findings" / "findings.json"
EXAMPLES = Path(__file__).resolve().parents[3] / "docs" / "examples"
GENERATED_AT = datetime(2026, 12, 8, tzinfo=UTC)
START = date(2026, 8, 1)


def m(day: int, home: str, away: str, hg: int, ag: int, season: str = "2026-27") -> Match:
    return Match(
        league=League.E0,
        season=season,
        date=START + timedelta(days=day),
        home_team=home,
        away_team=away,
        home_goals=hg,
        away_goals=ag,
    )


TEAMS = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]


@st.composite
def matches(draw: st.DrawFn, first_day: int = 0, last_day: int = 280) -> Match:
    """A random E0 2026-27 match between two of six teams (as in the backtest properties)."""
    home, away = draw(st.lists(st.sampled_from(TEAMS), min_size=2, max_size=2, unique=True))
    return m(
        draw(st.integers(first_day, last_day)),
        home,
        away,
        draw(st.integers(0, 4)),
        draw(st.integers(0, 4)),
    )


def counts(table: RateTable) -> list[tuple[str, int, int]]:
    return [(b.bucket.label, b.n, b.hits) for b in table.buckets]


# --- A season worked out by hand (min_matches_played=1) ---------------------------
#
#  Day  Match    Before kick-off (GF/m, GA/m, no-score, no-concede, run)      Observations
#  0    A 2-0 B  no history                                       -> not eligible
#  1    A 2-1 B  A 2.0, 0.0, 0, 1, NG1   B 0.0, 2.0, 1, 0, NG1    -> GG: hits for all
#  2    A 0-0 B  A 2.0, 0.5, 0, 0, GG1   B 0.5, 2.0, 0, 0, GG1    -> nobody scored
#  3    A 0-1 B  A 1.33, 0.33, 1, 1, NG1 B 0.33, 1.33, 1, 1, NG1  -> B scored, NG
#
#  Scoring (GF/m > 1.5): only A on days 1 (scored) and 2 (didn't), both after 0 blanks.
#  Conceding (GA/m > 0.5, strictly): only B. Day 1 after 0 clean sheets (conceded),
#    day 2 after 0 (didn't), day 3 after 1 (didn't). A's 0.5 on day 2 is not > 0.5.
#  GG (every team): day 1 both after NG1 (GG), day 2 both after GG = NG run 0 (NG),
#    day 3 both after NG1 (NG).

WORKED = [m(0, "A", "B", 2, 0), m(1, "A", "B", 2, 1), m(2, "A", "B", 0, 0), m(3, "A", "B", 0, 1)]


def test_worked_season_scoring_after_blanks() -> None:
    table = team_rates([WORKED], min_matches_played=1).score_after_blanks
    assert counts(table) == [("0", 2, 1), ("1", 0, 0), ("2+", 0, 0)]
    assert (table.overall.n, table.overall.hits, table.overall.rate) == (2, 1, 0.5)
    empty = table.buckets[1]
    assert empty.rate is None
    assert empty.interval is None


def test_worked_season_conceding_after_clean_sheets_uses_strict_threshold() -> None:
    table = team_rates([WORKED], min_matches_played=1).concede_after_clean_sheets
    assert counts(table) == [("0", 2, 1), ("1", 1, 0), ("2+", 0, 0)]
    assert table.overall.n == 3


def test_worked_season_gg_after_ng_runs() -> None:
    table = team_rates([WORKED], min_matches_played=1).gg_after_ng_runs
    assert counts(table) == [("0", 2, 0), ("1", 4, 2), ("2", 0, 0), ("3", 0, 0), ("4+", 0, 0)]
    assert (table.overall.n, table.overall.hits) == (6, 2)


def test_eligibility_needs_both_teams_to_have_enough_earlier_matches() -> None:
    # With 2 earlier matches required, day 1 drops out: only days 2 and 3 count.
    table = team_rates([WORKED], min_matches_played=2).gg_after_ng_runs
    assert table.overall.n == 4
    assert counts(table)[:2] == [("0", 2, 0), ("1", 2, 0)]


def test_buckets_cover_every_streak_length_exactly_once() -> None:
    for buckets in (STREAK_BUCKETS, NG_RUN_BUCKETS):
        for length in range(12):
            assert sum(b.contains(length) for b in buckets) == 1
    assert [b.label for b in NG_RUN_BUCKETS] == ["0", "1", "2", "3", "4+"]
    assert Bucket(label="2+", min=2, max=None).contains(99)


def test_rejects_mixed_or_repeated_league_seasons() -> None:
    with pytest.raises(ValueError, match="own list"):
        team_rates([[m(0, "A", "B", 1, 0), m(1, "A", "B", 1, 0, season="2025-26")]])
    with pytest.raises(ValueError, match="more than once"):
        team_rates([WORKED, WORKED])
    with pytest.raises(ValueError, match="at least one"):
        findings([[]])


# --- Rules --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "rule"),
    [("rule-season-averages.json", SEASON_AVERAGES), ("rule-after-a-blank.json", AFTER_A_BLANK)],
)
def test_packaged_rules_match_the_documented_examples(name: str, rule: Rule) -> None:
    assert Rule.model_validate_json((EXAMPLES / name).read_text(encoding="utf-8")) == rule


def test_baseline_rule_selects_every_eligible_match() -> None:
    assert Rule() == BASELINE


# --- Golden findings.json from the frozen snapshot ------------------------------------


def snapshot_seasons() -> list[list[Match]]:
    return [load_matches(SNAPSHOT / f"{lg.value}.csv", lg, "2026-27") for lg in League]


def test_findings_json_matches_golden_file_byte_for_byte() -> None:
    text = render(findings_file(findings(snapshot_seasons()), GENERATED_AT))
    assert text == GOLDEN.read_text(encoding="utf-8")


def test_findings_cover_the_seasons_and_rules_given() -> None:
    result = findings(snapshot_seasons())
    assert result.seasons == ["2026-27"]
    assert result.leagues == list(League)
    assert [r.id for r in result.rules] == ["baseline", "season_averages", "after_a_blank"]
    baseline = result.rules[0].result.overall
    # Every eligible match is one GG observation per team.
    assert result.team_rates.gg_after_ng_runs.overall.n == 2 * baseline.eligible


def test_findings_file_needs_an_aware_timestamp() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        findings_file(findings([WORKED]), datetime(2026, 12, 8))


# --- Properties -----------------------------------------------------------------------


@given(st.lists(matches(), max_size=60), st.integers(1, 4))
def test_bucket_counts_add_up_to_the_overall_count(season: list[Match], min_played: int) -> None:
    rates = team_rates([season], min_matches_played=min_played) if season else None
    if rates is None:
        return
    for _, table in rates:
        assert sum(b.n for b in table.buckets) == table.overall.n
        assert sum(b.hits for b in table.buckets) == table.overall.hits
        for b in table.buckets:
            assert 0 <= b.hits <= b.n
            if b.rate is not None and b.interval is not None:
                assert b.interval.low <= b.rate <= b.interval.high


@given(st.lists(matches(0, 140), max_size=40), st.lists(matches(141, 280), max_size=40))
def test_appending_later_matches_never_changes_earlier_observations(
    early: list[Match], late: list[Match]
) -> None:
    before = list(findings_module._observations(early, 2))
    after = list(findings_module._observations(early + late, 2))[: len(before)]
    assert after == before


# --- Optional: the published 16-season figures ------------------------------------------


@pytest.mark.slow
def test_sixteen_seasons_reproduce_the_published_findings() -> None:
    cache = Path(__file__).resolve().parents[3] / "data" / "raw"
    codes = [f"{y % 100:02d}{(y + 1) % 100:02d}" for y in range(2010, 2026)]
    paths = [
        (cache / c / f"{lg.value}.csv", lg, f"20{c[:2]}-{c[2:]}") for c in codes for lg in League
    ]
    if not all(p.is_file() for p, _, _ in paths):
        pytest.skip("run `uv run gg-tracker fetch --seasons 1011-2526` first")
    result = findings([load_matches(p, lg, season) for p, lg, season in paths])
    # The committed 16-season file (served by the web dev server and used by the web
    # tests) must be exactly what the engine produces from the real data.
    real = GOLDEN.with_name("findings-1011-2526.json").read_text(encoding="utf-8")
    assert render(findings_file(result, GENERATED_AT)) == real
    rates = result.team_rates
    assert counts(rates.score_after_blanks) == [
        ("0", 11441, rates.score_after_blanks.buckets[0].hits),
        ("1", 1684, rates.score_after_blanks.buckets[1].hits),
        ("2+", 251, rates.score_after_blanks.buckets[2].hits),
    ]
    rounded = {
        name: [round(100 * (b.rate or 0), 1) for b in table.buckets] for name, table in rates
    }
    assert rounded == {
        "score_after_blanks": [81.7, 81.5, 79.7],
        "concede_after_clean_sheets": [73.9, 73.5, 70.9],
        "gg_after_ng_runs": [53.6, 53.4, 52.3, 53.5, 53.3],
    }
    overall = {
        r.id: (round(100 * (r.result.overall.hit_rate or 0), 1), r.result.overall.selected)
        for r in result.rules
    }
    assert overall == {
        "baseline": (53.4, 19997),
        "season_averages": (59.8, 2116),
        "after_a_blank": (52.6, 6050),
    }
