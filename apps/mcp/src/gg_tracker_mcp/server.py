"""The gg-tracker MCP server: read-only tools and resources over stdio (ADR-0011).

Run it with the `gg-tracker-mcp` console script. It reads gg-tracker's published JSON
(https://psyrrasg.github.io/gg-tracker/data/) unless GG_TRACKER_DATA_URL points at a
local copy (see source.py). It never writes files, runs commands or fetches anything else.

Match data comes from football-data.co.uk (https://www.football-data.co.uk/), with thanks.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Awaitable, Sequence
from importlib.metadata import version
from typing import Annotated, Final, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import (
    MCPServerError,
    ResourceError,
    ResourceNotFoundError,
    ToolError,
)
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import BaseModel, Field

from gg_tracker_mcp import tools
from gg_tracker_mcp.data import DataError, DataStore
from gg_tracker_mcp.source import SourceError, resolve_source
from gg_tracker_mcp.teams import TeamNotFound
from gg_tracker_stats.models import League

__all__ = ["MAX_OUTPUT_CHARS", "build_server", "main"]

MAX_OUTPUT_CHARS: Final = 20_000
"""A hard cap on one tool result. The tools' own limits keep real results far below it."""

INSTRUCTIONS: Final = """\
gg-tracker: descriptive GG/NG and goals statistics for the current season of the
Premier League (E0), La Liga (SP1), Serie A (I1) and Bundesliga (D1). GG means both teams
scored; NG means at least one didn't. Percentages are 0-100. Goals per match are averages.

Start with list_leagues for the season and update time. Use league_overview for a league's
headline figures, team_stats for one team, screen_teams to find teams matching thresholds,
gg_by_matchday for the trend through the season, team_results for a team's recent matches,
and findings for whether streaks predict anything (they don't; season averages carry some
signal).

This is descriptive statistics, not betting advice. Runs and droughts describe past
matches only. Never present them as predictions or say a team is "due" a goal or a result.
Explain only what the returned figures show; don't add causes (chances, form, injuries)
the data doesn't contain.
Data: football-data.co.uk. For gambling support: https://www.begambleaware.org/
"""

READ_ONLY: Final = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)

LeagueArg = Annotated[
    League,
    Field(description="E0 = Premier League, SP1 = La Liga, I1 = Serie A, D1 = Bundesliga."),
]
TeamArg = Annotated[
    str,
    Field(
        description=(
            "Team name as used by football-data.co.uk (e.g. 'Man City', \"Nott'm Forest\") or "
            "its slug. Case, accents and punctuation don't matter; an unknown name returns "
            "suggestions."
        ),
        min_length=1,
        max_length=60,
    ),
]
VenueArg = Annotated[
    Literal["all", "home", "away"],
    Field(description="Which matches the figures cover: all, home only or away only."),
]
PerMatch = Annotated[float | None, Field(ge=0, le=10, description="Goals per match.")]
Pct = Annotated[float | None, Field(ge=0, le=100, description="Percentage, 0-100.")]
Streak = Annotated[int | None, Field(ge=0, le=60, description="Matches in a row.")]


def build_server(store: DataStore) -> MCPServer:
    """The server with every tool and resource bound to `store`."""
    server: MCPServer = MCPServer(
        name="gg-tracker",
        title="gg-tracker",
        description="Read-only GG/NG and goals statistics for Europe's top four leagues.",
        instructions=INSTRUCTIONS,
        website_url=tools.SITE_URL,
    )

    @server.tool(annotations=READ_ONLY)
    async def list_leagues() -> Annotated[CallToolResult, tools.LeaguesOut]:
        """List the four leagues with the season, matches played so far and when the data was
        last updated. Call this first to learn the league codes and how fresh the data is.
        """
        return await _result(tools.list_leagues(store))

    @server.tool(annotations=READ_ONLY)
    async def league_overview(league: LeagueArg) -> Annotated[CallToolResult, tools.OverviewOut]:
        """One league's season so far: GG % (share of matches where both teams scored),
        goals per match, over 2.5 goals %, home win / draw / away win %, and the longest and
        average GG and NG runs. All percentages are 0-100. Use for "how does this league
        compare?" questions; use team_stats for a single team.
        """
        return await _result(tools.league_overview(store, league))

    @server.tool(annotations=READ_ONLY)
    async def team_stats(
        league: LeagueArg, team: TeamArg
    ) -> Annotated[CallToolResult, tools.TeamOut]:
        """One team's season so far, for all, home and away matches: goals for and against
        (totals and per match), GG/NG counts and GG %, the current GG or NG run (e.g. "GG 3"
        = the last 3 matches were GG), the last five outcomes newest first, and how many
        matches in a row they have gone without scoring or conceding. Also the last match.
        These describe the past; they are not predictions.
        """
        return await _result(tools.team_stats(store, league, team))

    @server.tool(annotations=READ_ONLY)
    async def screen_teams(
        league: LeagueArg,
        venue: VenueArg = "all",
        min_goals_for_per_match: PerMatch = None,
        max_goals_for_per_match: PerMatch = None,
        min_goals_against_per_match: PerMatch = None,
        max_goals_against_per_match: PerMatch = None,
        min_gg_pct: Pct = None,
        max_gg_pct: Pct = None,
        current_run: Annotated[
            Literal["GG", "NG"] | None,
            Field(description="Only teams whose current run is of this kind."),
        ] = None,
        min_run_length: Annotated[
            int, Field(ge=1, le=60, description="With current_run: the run's minimum length.")
        ] = 1,
        min_no_score_streak: Streak = None,
        min_no_concede_streak: Streak = None,
        sort_by: Annotated[
            tools.SortKey,
            Field(description="'team' sorts A-Z; any other field sorts high to low."),
        ] = "team",
        limit: Annotated[
            int, Field(ge=1, le=tools.MAX_SCREEN_TEAMS, description="Most teams to return.")
        ] = tools.MAX_SCREEN_TEAMS,
    ) -> Annotated[CallToolResult, tools.ScreenOut]:
        """Find teams in one league whose all/home/away figures meet every given threshold
        (min/max bounds are inclusive; omitted filters are ignored). Examples: teams
        averaging at least 2 goals per match at home; teams on an NG run of 3 or more; teams
        that have gone 2+ matches without scoring. Returns compact rows plus how many
        matched. A filter describes the season so far; it does not pick likely results.
        """
        return await _result(
            tools.screen_teams(
                store,
                league,
                venue=venue,
                min_goals_for_per_match=min_goals_for_per_match,
                max_goals_for_per_match=max_goals_for_per_match,
                min_goals_against_per_match=min_goals_against_per_match,
                max_goals_against_per_match=max_goals_against_per_match,
                min_gg_pct=min_gg_pct,
                max_gg_pct=max_gg_pct,
                current_run=current_run,
                min_run_length=min_run_length,
                min_no_score_streak=min_no_score_streak,
                min_no_concede_streak=min_no_concede_streak,
                sort_by=sort_by,
                limit=limit,
            )
        )

    @server.tool(annotations=READ_ONLY)
    async def gg_by_matchday(league: LeagueArg) -> Annotated[CallToolResult, tools.MatchdaysOut]:
        """GG % (0-100) for each matchday of one league's season so far, with match counts
        and whether every team has played that matchday yet. Use for trends through the
        season; compare with season_gg_pct.
        """
        return await _result(tools.gg_by_matchday(store, league))

    @server.tool(annotations=READ_ONLY)
    async def team_results(
        league: LeagueArg,
        team: TeamArg,
        last_n: Annotated[
            int, Field(ge=1, le=tools.MAX_RESULTS, description="How many recent matches.")
        ] = 10,
    ) -> Annotated[CallToolResult, tools.ResultsOut]:
        """One team's results this season, newest first: date, matchday, home or away,
        opponent, score from the team's side (goals for first), W/D/L and GG/NG. Use for
        "how have they done lately?"; use team_stats for season totals.
        """
        return await _result(tools.team_results(store, league, team, last_n))

    @server.tool(annotations=READ_ONLY)
    async def findings() -> Annotated[CallToolResult, tools.FindingsOut]:
        """Summary of gg-tracker's backtest "Is a goal ever due?" over every completed season
        since 2010-11: whether teams score more after blanks, concede more after clean
        sheets, or see more GG after NG runs (rates by streak length with 95 % intervals),
        and how simple rules compare with the GG baseline. Use whenever someone asks if a
        streak makes a goal or result "due", or how predictive the stats are. When answering,
        state the sample the result comes from: the number of seasons and their span, as
        given in `seasons` (e.g. "16 completed seasons, 2010-11 to 2025-26").
        """
        return await _result(tools.findings(store))

    @server.resource(
        "gg-tracker://leagues/{code}/overview",
        name="league-overview",
        description="A league's season overview (same as the league_overview tool), as JSON.",
        mime_type="application/json",
    )
    async def overview_resource(code: str) -> str:
        try:
            league = League(code.upper())
        except ValueError as exc:
            raise ResourceNotFoundError(f"Unknown league {code!r}. Use E0, SP1, I1 or D1.") from exc
        return _json(await _model(tools.league_overview(store, league), ResourceError))

    @server.resource(
        "gg-tracker://findings",
        name="findings",
        description='Summary of "Is a goal ever due?" (same as the findings tool), as JSON.',
        mime_type="application/json",
    )
    async def findings_resource() -> str:
        return _json(await _model(tools.findings(store), ResourceError))

    return server


async def _model[M: BaseModel](work: Awaitable[M], error: type[MCPServerError] = ToolError) -> M:
    """Await a tool, turning expected failures into friendly tool (or resource) errors.

    The SDK passes the message of a ToolError or ResourceError to the client; any other
    exception counts as a crash and its text is withheld.
    """
    try:
        result = await work
    except (DataError, TeamNotFound) as exc:
        raise error(str(exc)) from exc
    if len(_json(result)) > MAX_OUTPUT_CHARS:
        raise error("The result is too large. Narrow the request (for example a lower limit).")
    return result


async def _result(work: Awaitable[BaseModel]) -> CallToolResult:
    """The tool result: compact JSON text plus the same data as structured content.

    The SDK would pretty-print the text (indent=2); compact JSON costs the model fewer
    tokens. The output schema still comes from the model in the return annotation.
    """
    model = await _model(work)
    return CallToolResult(
        content=[TextContent(type="text", text=_json(model))],
        structured_content=model.model_dump(mode="json"),
    )


def _json(model: BaseModel) -> str:
    return model.model_dump_json(exclude_none=False)


def main(argv: Sequence[str] | None = None) -> None:
    """Console script: serve over stdio. `--version` prints the version and exits."""
    parser = argparse.ArgumentParser(
        prog="gg-tracker-mcp",
        description="Read-only MCP server (stdio) for gg-tracker's football statistics.",
    )
    parser.add_argument(
        "--version", action="version", version=f"gg-tracker-mcp {version('gg-tracker-mcp')}"
    )
    parser.parse_args(argv)
    try:
        source = resolve_source()
    except SourceError as exc:
        print(f"gg-tracker-mcp: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    # httpx logs every request at INFO; stderr is the client's log, so keep it quiet.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    build_server(DataStore(source)).run("stdio")


if __name__ == "__main__":
    main()
