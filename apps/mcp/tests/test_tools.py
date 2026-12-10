"""The tools' logic against the golden fixtures: no network, no MCP session."""

import re

import pytest

from gg_tracker_mcp import tools
from gg_tracker_mcp.data import DataStore
from gg_tracker_mcp.server import MAX_OUTPUT_CHARS
from gg_tracker_mcp.teams import TeamNotFound
from gg_tracker_stats.export import TeamStats
from gg_tracker_stats.models import League

from .mcp_golden import league, raw

pytestmark = pytest.mark.anyio

E0 = league("E0")


def team(name: str) -> TeamStats:
    return next(t for t in E0.teams if t.team == name)


async def test_list_leagues(store: DataStore) -> None:
    out = await tools.list_leagues(store)
    assert out.season == raw("index.json")["season"] == "2026-27"
    assert [(lg.code, lg.name) for lg in out.leagues] == [
        (League.E0, "Premier League"),
        (League.SP1, "La Liga"),
        (League.I1, "Serie A"),
        (League.D1, "Bundesliga"),
    ]
    assert out.data_updated.endswith("Z")
    assert out.source == "Match data: football-data.co.uk."


async def test_league_overview(store: DataStore) -> None:
    out = await tools.league_overview(store, League.E0)
    assert out.league == "Premier League"
    assert out.matches == E0.overview.matches == 130
    assert out.gg_pct == round(E0.overview.gg_pct, 1) == 50.8
    assert out.ng_runs is not None
    assert (out.ng_runs.longest, out.ng_runs.longest_holders) == (10, ["Brighton"])
    assert "not betting advice" in out.note


async def test_team_stats_matches_the_league_file(store: DataStore) -> None:
    out = await tools.team_stats(store, League.E0, "brighton")
    brighton = team("Brighton").all
    assert brighton.current_run is not None
    assert out.team == "Brighton"
    assert out.all.matches == brighton.matches
    assert out.all.goals_for == brighton.goals_for
    assert out.all.current_run == f"{brighton.current_run.kind} {brighton.current_run.length}"
    assert out.all.last5_newest_first == " ".join(brighton.last5)
    assert out.all.no_score_streak == brighton.no_score_streak == 3
    assert out.team_page == "https://psyrrasg.github.io/gg-tracker/#/league/E0/team/brighton"
    assert re.fullmatch(r"\d+-\d+", out.last_match.score)


async def test_team_stats_unknown_team_suggests(store: DataStore) -> None:
    with pytest.raises(TeamNotFound, match="Did you mean: Man City"):
        await tools.team_stats(store, League.E0, "Man Citty")


async def test_screen_teams_filters_inclusively(store: DataStore) -> None:
    out = await tools.screen_teams(store, League.E0, current_run="NG", min_run_length=2)
    assert out.filters == {"current_run": "NG", "min_run_length": 2}
    assert out.matched == out.shown == len(out.teams) > 0
    for row in out.teams:
        assert row.current_run is not None
        kind, length = row.current_run.split()
        assert kind == "NG" and int(length) >= 2

    expected = sorted(
        t.team
        for t in E0.teams
        if (t.home.goals_for_per_match or 0) >= 2.0
        and t.home.goals_against_per_match is not None
        and t.home.goals_against_per_match <= 1.0
    )
    home = await tools.screen_teams(
        store,
        League.E0,
        venue="home",
        min_goals_for_per_match=2.0,
        max_goals_against_per_match=1.0,
    )
    assert [r.team for r in home.teams] == expected
    assert home.venue == "home"


async def test_screen_teams_droughts_and_sorting(store: DataStore) -> None:
    out = await tools.screen_teams(
        store, League.E0, min_no_score_streak=1, sort_by="no_score_streak"
    )
    streaks = [r.no_score_streak for r in out.teams]
    assert streaks == sorted(streaks, reverse=True)
    assert all(s >= 1 for s in streaks)
    assert out.teams[0].team == "Brighton"

    by_run = await tools.screen_teams(store, League.E0, sort_by="current_run")
    lengths = [int(r.current_run.split()[1]) for r in by_run.teams if r.current_run]
    assert lengths == sorted(lengths, reverse=True)


async def test_screen_teams_caps_the_list(store: DataStore) -> None:
    out = await tools.screen_teams(store, League.E0, limit=3)
    assert (out.matched, out.shown, len(out.teams)) == (20, 3, 3)
    capped = await tools.screen_teams(store, League.E0, limit=500)
    assert capped.shown == tools.MAX_SCREEN_TEAMS


async def test_screen_teams_nothing_matches(store: DataStore) -> None:
    out = await tools.screen_teams(store, League.E0, min_gg_pct=100, max_gg_pct=100)
    assert (out.matched, out.teams) == (0, [])


async def test_gg_by_matchday(store: DataStore) -> None:
    out = await tools.gg_by_matchday(store, League.E0)
    assert [d.matchday for d in out.matchdays] == [d.matchday for d in E0.gg_by_matchday]
    assert sum(d.matches for d in out.matchdays) == 130
    assert out.season_gg_pct == 50.8


async def test_team_results_agree_with_the_league_file(store: DataStore) -> None:
    out = await tools.team_results(store, League.E0, "Arsenal", last_n=5)
    arsenal = team("Arsenal")
    assert out.played == arsenal.all.matches
    assert [r.outcome for r in out.results_newest_first] == arsenal.all.last5
    last = arsenal.last_match
    first = out.results_newest_first[0]
    assert (first.date, first.opponent, first.venue) == (
        last.date.isoformat(),
        last.opponent,
        last.venue,
    )
    assert first.score == f"{last.goals_for}-{last.goals_against}"
    dates = [r.date for r in out.results_newest_first]
    assert dates == sorted(dates, reverse=True)


async def test_team_results_caps_last_n(store: DataStore) -> None:
    out = await tools.team_results(store, League.E0, "Arsenal", last_n=999)
    assert out.shown == out.played == 13
    one = await tools.team_results(store, League.E0, "Arsenal", last_n=0)
    assert one.shown == 1


async def test_findings_says_streaks_are_not_due(store: DataStore) -> None:
    out = await tools.findings(store)
    assert out.answer.startswith("No.")
    assert "did pick out matches" in out.season_averages
    assert out.seasons == "16 completed seasons, 2010-11 to 2025-26"
    assert out.leagues == ["Premier League", "La Liga", "Serie A", "Bundesliga"]
    assert out.eligible_matches == 19997
    assert [t.question for t in out.streak_tables] == list(tools.TABLE_QUESTIONS.values())
    assert out.rules[0].rule == "Every eligible match"
    averages = out.rules[1]
    assert averages.gg_rate_pct == 59.8
    assert averages.interval_95_pct == (57.7, 61.9)
    assert out.page.endswith("#/findings")


async def test_verdict_matches_the_site(store: DataStore) -> None:
    # The web test pins the same answer for the same file (findings/text.test.ts).
    assert tools.verdict(await store.findings()) == (False, True)


@pytest.mark.parametrize("code", list(League))
async def test_largest_outputs_stay_under_the_cap(store: DataStore, code: League) -> None:
    teams = league(code.value).teams
    outputs = [
        await tools.list_leagues(store),
        await tools.league_overview(store, code),
        await tools.screen_teams(store, code),
        await tools.gg_by_matchday(store, code),
        await tools.findings(store),
    ]
    for t in teams:
        outputs.append(await tools.team_stats(store, code, t.team))
        outputs.append(await tools.team_results(store, code, t.team, last_n=38))
    for out in outputs:
        assert len(out.model_dump_json()) < MAX_OUTPUT_CHARS / 2


DUE_CLAIM = re.compile(r"\b(is|are|looks?|seems?)\s+due\b|\boverdue\b|\bwill score\b", re.I)


async def test_outputs_never_claim_a_team_is_due(store: DataStore) -> None:
    texts = [
        (await tools.findings(store)).model_dump_json(),
        (await tools.team_stats(store, League.E0, "Brighton")).model_dump_json(),
        (await tools.screen_teams(store, League.E0, min_no_score_streak=1)).model_dump_json(),
    ]
    for text in texts:
        assert not DUE_CLAIM.search(text), text
