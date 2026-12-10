"""The golden fixture data, for the MCP server's tests (importable as `mcp_golden`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

from gg_tracker_stats.export import LeagueFile

FIXTURES = Path(__file__).resolve().parents[3] / "packages/gg-tracker-stats/tests/fixtures"
EXPECTED = FIXTURES / "expected"
FINDINGS = FIXTURES / "expected_findings/findings-1011-2526.json"

Json = dict[str, object]


def obj(value: object) -> Json:
    """Narrow a JSON value to an object."""
    assert isinstance(value, dict)
    return cast(Json, value)


def items(value: object) -> list[Json]:
    """Narrow a JSON value to a list of objects."""
    assert isinstance(value, list)
    return [obj(v) for v in value]


def raw(relative: str) -> Json:
    """A golden file as plain JSON, e.g. raw("leagues/E0.json")."""
    return obj(json.loads((EXPECTED / relative).read_text(encoding="utf-8")))


def league(code: str) -> LeagueFile:
    """A golden league file through the exporter's strict model."""
    return LeagueFile.model_validate(raw(f"leagues/{code}.json"))
