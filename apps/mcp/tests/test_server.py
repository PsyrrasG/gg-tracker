"""The server through a real MCP client session, in memory: tools, schemas, resources."""

import json
import re
from collections.abc import AsyncIterator

import pytest
from mcp import Client
from mcp.types import TextContent

from gg_tracker_mcp.data import DataStore
from gg_tracker_mcp.server import INSTRUCTIONS, build_server

pytestmark = pytest.mark.anyio

TOOLS = {
    "list_leagues": {},
    "league_overview": {"league": "E0"},
    "team_stats": {"league": "SP1", "team": "Real Madrid"},
    "screen_teams": {"league": "I1", "venue": "away", "min_goals_for_per_match": 1.5},
    "gg_by_matchday": {"league": "D1"},
    "team_results": {"league": "E0", "team": "Manchester City", "last_n": 3},
    "findings": {},
}


@pytest.fixture
async def client(store: DataStore) -> AsyncIterator[Client]:
    async with Client(build_server(store)) as session:
        yield session


def text(result: object) -> str:
    content = getattr(result, "content", [])
    assert content and isinstance(content[0], TextContent)
    return content[0].text


async def test_lists_exactly_the_read_only_tools(client: Client) -> None:
    listed = (await client.list_tools()).tools
    assert {t.name for t in listed} == set(TOOLS)
    for tool in listed:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.output_schema is not None, tool.name
        assert tool.description and len(tool.description) > 80, tool.name


async def test_league_argument_is_an_enum(client: Client) -> None:
    tool = next(t for t in (await client.list_tools()).tools if t.name == "league_overview")
    schema = json.dumps(tool.input_schema)
    assert '"enum": ["E0", "SP1", "I1", "D1"]' in schema
    assert "E0 = Premier League" in schema


@pytest.mark.parametrize(("name", "args"), TOOLS.items())
async def test_calls_every_tool(client: Client, name: str, args: dict[str, object]) -> None:
    result = await client.call_tool(name, args)
    assert result.is_error is False, text(result)
    body = text(result)
    assert "\n" not in body  # compact JSON, not pretty-printed
    assert json.loads(body) == result.structured_content


async def test_unknown_team_is_a_friendly_tool_error(client: Client) -> None:
    result = await client.call_tool("team_stats", {"league": "E0", "team": "Arsenul"})
    assert result.is_error is True
    assert "Did you mean: Arsenal" in text(result)


async def test_bad_arguments_are_rejected(client: Client) -> None:
    for args in (
        {"league": "XX"},
        {"league": "E0", "limit": 500},
        {"league": "E0", "min_gg_pct": 150},
    ):
        result = await client.call_tool("screen_teams", args)
        assert result.is_error is True, args


async def test_resources(client: Client) -> None:
    templates = (await client.list_resource_templates()).resource_templates
    assert [t.uri_template for t in templates] == ["gg-tracker://leagues/{code}/overview"]
    resources = (await client.list_resources()).resources
    assert [str(r.uri) for r in resources] == ["gg-tracker://findings"]

    overview = await client.read_resource("gg-tracker://leagues/sp1/overview")
    first = overview.contents[0]
    assert json.loads(getattr(first, "text", ""))["league"] == "La Liga"
    findings = await client.read_resource("gg-tracker://findings")
    assert json.loads(getattr(findings.contents[0], "text", ""))["answer"].startswith("No.")


async def test_unknown_league_resource_errors(client: Client) -> None:
    with pytest.raises(Exception, match="Unknown league"):
        await client.read_resource("gg-tracker://leagues/XX/overview")


DUE = re.compile(r"\b(is|are)\s+due\b|\bwill score\b|\boverdue\b", re.I)


async def test_descriptions_stay_honest(client: Client) -> None:
    texts = [INSTRUCTIONS] + [t.description or "" for t in (await client.list_tools()).tools]
    for t in texts:
        assert not DUE.search(t.replace('say a team is "due"', "")), t
    assert "not betting advice" in INSTRUCTIONS
    credit = "Data: football-data.co.uk. For gambling support: https://www.begambleaware.org/"
    assert credit in INSTRUCTIONS.splitlines()
