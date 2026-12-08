"""Write the site's static JSON and the JSON Schema that describes it.

The export models below are the public data contract read by the web app and the MCP
server. They are separate from the internal stats models, so internal changes can't
change the contract by accident; see docs/adr/0005-json-data-contract.md.

Output is deterministic: fields in model order, full-precision floats, UTF-8, "\\n"
line endings, teams sorted by name, and a generated_at that the caller passes in.

Regenerate the committed schemas with:

    uv run python -m gg_tracker_stats.export schemas

Data source: football-data.co.uk (https://www.football-data.co.uk/).
"""

import datetime as dt
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from gg_tracker_stats.models import League, Match
from gg_tracker_stats.stats.league import gg_by_matchday, league_overview
from gg_tracker_stats.stats.team import Outcome, Venue, league_team_stats

__all__ = [
    "SCHEMA_VERSION",
    "IndexFile",
    "LastMatch",
    "LeagueFile",
    "LeagueIndexEntry",
    "LeagueOverview",
    "LeagueRef",
    "MatchdayStats",
    "Run",
    "RunRecord",
    "Source",
    "TeamStats",
    "VenueStats",
    "export_site",
    "main",
    "render",
    "schema_documents",
    "write_schemas",
]

SCHEMA_VERSION: Final = 1
"""Bump on any breaking change to the files below (see ADR-0005)."""

SCHEMA_BASE_URL: Final = "https://github.com/PsyrrasG/gg-tracker/blob/main/schemas"

SOURCE_NAME: Final = "football-data.co.uk"
SOURCE_URL: Final = "https://www.football-data.co.uk/"
SOURCE_CREDIT: Final = (
    "Match data comes from football-data.co.uk, which publishes it for free. Many thanks."
)
SOURCE_NOTE: Final = (
    "This is descriptive statistics, not betting advice. Past results, streaks and runs "
    "do not tell you what will happen next. If you bet, only stake what you can afford "
    "to lose. For help, visit BeGambleAware: https://www.begambleaware.org/"
)

Count = Annotated[int, Field(ge=0)]
Positive = Annotated[int, Field(ge=1)]
Pct = Annotated[float, Field(ge=0, le=100, description="Percentage from 0 to 100.")]


class _ExportModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", from_attributes=True)


# --- Shared pieces ----------------------------------------------------------------


class LeagueRef(_ExportModel):
    code: League = Field(description="football-data.co.uk division code.")
    name: str


class Source(_ExportModel):
    name: Literal["football-data.co.uk"] = SOURCE_NAME
    url: Literal["https://www.football-data.co.uk/"] = SOURCE_URL
    credit: str = SOURCE_CREDIT
    note: str = Field(default=SOURCE_NOTE, description="Responsible-gambling note.")


class Run(_ExportModel):
    """An unbroken stretch of matches with the same GG/NG outcome."""

    kind: Outcome
    length: Positive


# --- index.json ----------------------------------------------------------------------


class LeagueIndexEntry(_ExportModel):
    code: League
    name: str
    matches: Positive = Field(description="Played matches in the league file.")
    last_date: dt.date = Field(description="Date of the latest match included.")
    file: str = Field(description="Path of the league file, relative to index.json.")


class IndexFile(_ExportModel):
    """index.json: what was exported, when, and from where."""

    schema_version: Literal[1] = SCHEMA_VERSION
    season: str = Field(description='Season such as "2026-27".')
    generated_at: AwareDatetime = Field(description="When the files were built, in UTC.")
    source: Source = Source()
    leagues: list[LeagueIndexEntry]


# --- leagues/{code}.json ---------------------------------------------------------------


class RunRecord(_ExportModel):
    """League-wide summary of every team's runs of one outcome this season."""

    kind: Outcome
    longest: Positive
    holders: list[str] = Field(description="Teams with a run of the longest length, sorted.")
    average: float = Field(description="Mean run length over all runs of this kind.")


class LeagueOverview(_ExportModel):
    matches: Positive
    last_date: dt.date
    gg_pct: Pct
    goals_per_match: float
    over25_pct: Pct = Field(description="Share of matches with three or more goals, 0 to 100.")
    home_win_pct: Pct
    draw_pct: Pct
    away_win_pct: Pct
    gg_runs: RunRecord | None = Field(description="None if no GG match has been played.")
    ng_runs: RunRecord | None = Field(description="None if no NG match has been played.")


class MatchdayStats(_ExportModel):
    """GG figures for one matchday, derived from each team's game numbers (ADR-0003)."""

    matchday: Positive
    matches: Positive
    gg: Count
    gg_pct: Pct
    teams_done: Count = Field(description="Teams that have played at least this many games.")
    teams: Positive
    complete: bool = Field(description="True when every team has played this many games.")


class VenueStats(_ExportModel):
    """A team's figures over all, home or away matches. Averages are None with no matches."""

    matches: Count
    gg: Count
    ng: Count
    goals_for: Count
    goals_against: Count
    goals_for_per_match: float | None
    goals_against_per_match: float | None
    gg_pct: Annotated[float, Field(ge=0, le=100)] | None = Field(
        description="Share of matches that were GG, 0 to 100."
    )
    current_run: Run | None
    last5: list[Outcome] = Field(description="Up to five latest outcomes, newest first.")
    no_score_streak: Count = Field(description="Latest consecutive matches without scoring.")
    no_concede_streak: Count = Field(description="Latest consecutive matches without conceding.")


class LastMatch(_ExportModel):
    """A team's most recent match, from that team's side."""

    date: dt.date
    opponent: str
    venue: Venue
    goals_for: Count
    goals_against: Count


class TeamStats(_ExportModel):
    team: str
    all: VenueStats
    home: VenueStats
    away: VenueStats
    last_match: LastMatch


class LeagueFile(_ExportModel):
    """leagues/{code}.json: one league's season so far."""

    schema_version: Literal[1] = SCHEMA_VERSION
    league: LeagueRef
    season: str
    overview: LeagueOverview
    gg_by_matchday: list[MatchdayStats]
    teams: list[TeamStats] = Field(description="Every team in the league, sorted by name.")


# --- Writing -----------------------------------------------------------------------------


def render(model: BaseModel) -> str:
    """The exact text written for an export model."""
    return model.model_dump_json(indent=2) + "\n"


def export_site(
    matches_by_league: Mapping[League, Sequence[Match]],
    season: str,
    out_dir: str | os.PathLike[str],
    generated_at: dt.datetime,
) -> list[Path]:
    """Write index.json and leagues/{code}.json for one season. Returns the paths written."""
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    if not matches_by_league:
        raise ValueError("export needs at least one league")
    root = Path(out_dir)
    written: list[Path] = []
    index_leagues: list[LeagueIndexEntry] = []
    for league in sorted(matches_by_league, key=list(League).index):
        matches = matches_by_league[league]
        _check_matches(league, season, matches)
        league_file = _league_file(league, season, matches)
        relative = f"leagues/{league.value}.json"
        written.append(_write(root / relative, league_file))
        index_leagues.append(
            LeagueIndexEntry(
                code=league,
                name=league.display_name,
                matches=league_file.overview.matches,
                last_date=league_file.overview.last_date,
                file=relative,
            )
        )
    index = IndexFile(
        season=season,
        generated_at=generated_at.astimezone(dt.UTC),
        leagues=index_leagues,
    )
    written.insert(0, _write(root / "index.json", index))
    return written


def _league_file(league: League, season: str, matches: Sequence[Match]) -> LeagueFile:
    return LeagueFile(
        league=LeagueRef(code=league, name=league.display_name),
        season=season,
        overview=LeagueOverview.model_validate(league_overview(matches)),
        gg_by_matchday=[MatchdayStats.model_validate(day) for day in gg_by_matchday(matches)],
        teams=[TeamStats.model_validate(team) for team in league_team_stats(matches)],
    )


def _check_matches(league: League, season: str, matches: Sequence[Match]) -> None:
    if not matches:
        raise ValueError(f"no matches given for {league.value}")
    for match in matches:
        if match.league is not league:
            raise ValueError(f"{match.league.value} matches given for {league.value}")
        if match.season != season:
            raise ValueError(
                f"{league.value} has a match from {match.season}, expected season {season}"
            )


def _write(path: Path, model: BaseModel) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(render(model).encode("utf-8"))
    return path


# --- Schemas -------------------------------------------------------------------------------

_SCHEMA_MODELS: Final[dict[str, type[BaseModel]]] = {
    "index.schema.json": IndexFile,
    "league.schema.json": LeagueFile,
}


def schema_documents() -> dict[str, str]:
    """The text of each committed JSON Schema file, generated from the export models."""
    documents: dict[str, str] = {}
    for name, model in _SCHEMA_MODELS.items():
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"{SCHEMA_BASE_URL}/{name}",
            **model.model_json_schema(mode="serialization"),
        }
        documents[name] = json.dumps(schema, indent=2, ensure_ascii=False) + "\n"
    return documents


def write_schemas(out_dir: str | os.PathLike[str]) -> list[Path]:
    """Write every schema document into out_dir. Returns the paths written."""
    root = Path(out_dir)
    root.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for name, text in schema_documents().items():
        path = root / name
        path.write_bytes(text.encode("utf-8"))
        paths.append(path)
    return paths


def main(argv: Sequence[str] | None = None) -> int:
    """Regenerate the schemas: python -m gg_tracker_stats.export [DIR] (default: schemas)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) > 1:
        print("usage: python -m gg_tracker_stats.export [DIR]", file=sys.stderr)
        return 2
    for path in write_schemas(args[0] if args else "schemas"):
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
