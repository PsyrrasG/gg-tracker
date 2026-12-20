"""Write the site's static JSON and the JSON Schema that describes it.

The export models below are the public data contract read by the web app and the MCP
server. They are separate from the internal stats models, so internal changes can't
change the contract by accident; see docs/adr/0005-json-data-contract.md.

Output is deterministic: fields in model order, full-precision floats, UTF-8, "\\n"
line endings, teams sorted by name, matches in date and kickoff order, and a generated_at
that the caller passes in.

Regenerate the committed schemas with:

    uv run gg-tracker schemas

Data source: football-data.co.uk (https://www.football-data.co.uk/).
"""

import datetime as dt
import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from gg_tracker_stats.backtest import Summary
from gg_tracker_stats.findings import Findings, RateTable
from gg_tracker_stats.fixtures.competitions import CompetitionKind
from gg_tracker_stats.fixtures.provider import FixtureStatus
from gg_tracker_stats.fixtures.windows import TIMEZONE, WindowKind
from gg_tracker_stats.models import League, Match
from gg_tracker_stats.slugs import SLUG_PATTERN, team_slugs
from gg_tracker_stats.stats.league import gg_by_matchday, league_overview, match_matchdays
from gg_tracker_stats.stats.team import Outcome, Venue, league_team_stats

__all__ = [
    "SCHEMA_VERSION",
    "FindingsFile",
    "Fixture",
    "FixtureCompetition",
    "FixtureTeam",
    "FixtureWindow",
    "FixturesFile",
    "FixturesSource",
    "IndexFile",
    "LastMatch",
    "LeagueFile",
    "LeagueIndexEntry",
    "LeagueOverview",
    "LeagueRef",
    "MatchRecord",
    "MatchSide",
    "MatchdayStats",
    "MatchesFile",
    "Run",
    "RunRecord",
    "Source",
    "TeamStats",
    "VenueStats",
    "export_findings",
    "export_fixtures",
    "export_site",
    "findings_file",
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

FIXTURES_SOURCE_NAME: Final = "football-data.org"
FIXTURES_SOURCE_URL: Final = "https://www.football-data.org/"
FIXTURES_CREDIT: Final = "Fixtures come from football-data.org's free API. Many thanks."
FIXTURES_FRESHNESS: Final = (
    "football-data.org's free tier publishes schedules with a delay, so a late change to "
    "a kick-off time may not show here yet. Check the official league site before relying on it."
)

Count = Annotated[int, Field(ge=0)]
Positive = Annotated[int, Field(ge=1)]
Pct = Annotated[float, Field(ge=0, le=100, description="Percentage from 0 to 100.")]
Rate = Annotated[float, Field(ge=0, le=1, description="Proportion from 0 to 1.")]
Slug = Annotated[
    str,
    Field(
        pattern=SLUG_PATTERN,
        description="URL slug for the team, unique within its league (ADR-0009).",
    ),
]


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
    matches_file: str | None = Field(
        default=None,
        description="Path of the league's matches file, relative to index.json.",
    )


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
    # Added later, so optional in the contract (ADR-0005); the exporter always fills them.
    wins: Count | None = None
    draws: Count | None = None
    losses: Count | None = None
    points: Count | None = Field(
        default=None, description="3 per win and 1 per draw; official deductions aren't included."
    )
    goal_difference: int | None = Field(default=None, description="Goals for minus goals against.")


class LastMatch(_ExportModel):
    """A team's most recent match, from that team's side."""

    date: dt.date
    opponent: str
    venue: Venue
    goals_for: Count
    goals_against: Count


class TeamStats(_ExportModel):
    team: str
    slug: Slug | None = None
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


# --- matches/{code}.json --------------------------------------------------------------


class MatchSide(_ExportModel):
    slug: Slug
    name: str


class MatchRecord(_ExportModel):
    """One played match, full time."""

    date: dt.date
    kickoff: str | None = Field(
        pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$",
        description='Kickoff as "HH:MM" UK time, as football-data.co.uk gives it; None if unknown.',
    )
    matchday: Positive = Field(description="Matchday derived from game order (ADR-0003).")
    home: MatchSide
    away: MatchSide
    home_goals: Count
    away_goals: Count
    is_gg: bool = Field(description="Both teams scored.")


class MatchesFile(_ExportModel):
    """matches/{code}.json: every played match of one league's season, oldest first."""

    schema_version: Literal[1] = SCHEMA_VERSION
    league: LeagueRef
    season: str
    matches: list[MatchRecord] = Field(description="Sorted by date, then kickoff time.")


# --- findings.json ---------------------------------------------------------------------


class RateInterval(_ExportModel):
    """A Wilson 95 % score interval for a proportion."""

    low: Rate
    high: Rate


class RateStat(_ExportModel):
    n: Count = Field(description="Observations: one team in one eligible match.")
    hits: Count
    rate: Rate | None = Field(description="hits / n; None if n is 0.")
    interval: RateInterval | None = Field(description="Wilson 95 % interval; None if n is 0.")


class RateBucket(_ExportModel):
    """Observations whose streak length was in [min, max] (max None: or more)."""

    label: str = Field(description='Display label such as "0", "1" or "2+".')
    min: Count
    max: Count | None
    n: Count
    hits: Count
    rate: Rate | None
    interval: RateInterval | None


class TeamRateTable(_ExportModel):
    """How often an outcome followed each streak length, for teams meeting a condition."""

    condition: str = Field(description="Which teams' observations count.")
    outcome: str = Field(description="What counts as a hit.")
    streak: str = Field(description="What the bucket's streak length counts.")
    overall: RateStat
    buckets: list[RateBucket]


class TeamRates(_ExportModel):
    score_after_blanks: TeamRateTable
    concede_after_clean_sheets: TeamRateTable
    gg_after_ng_runs: TeamRateTable


class RuleStreakRange(_ExportModel):
    min: Count | None
    max: Count | None


class RuleSide(_ExportModel):
    """Conditions on one side's record before kick-off; None means no condition."""

    gf_per_match_above: float | None
    ga_per_match_above: float | None
    no_score_streak: RuleStreakRange | None
    no_concede_streak: RuleStreakRange | None
    ng_run_min: Positive | None


class RuleSpec(_ExportModel):
    """The exact backtest rule (docs/adr/0004-backtest-methodology.md)."""

    min_matches_played: Positive
    view: Literal["all", "venue"]
    home: RuleSide
    away: RuleSide
    target: Outcome


class RuleSummary(_ExportModel):
    eligible: Count = Field(description="Matches where both teams had enough earlier ones.")
    selected: Count = Field(description="Eligible matches the rule picked.")
    hits: Count = Field(description="Selected matches that ended GG.")
    rate: Rate | None = Field(description="hits / selected; None if none were selected.")
    interval: RateInterval | None
    baseline_rate: Rate | None = Field(description="GG rate over every eligible match.")


class RuleSeason(RuleSummary):
    season: str


class RuleFinding(_ExportModel):
    id: Literal["baseline", "season_averages", "after_a_blank"]
    name: str
    rule: RuleSpec
    overall: RuleSummary
    by_season: list[RuleSeason] = Field(description="One entry per season, oldest first.")


class FindingsMethod(_ExportModel):
    min_matches_played: Positive = Field(description="Earlier matches both teams needed.")
    view: Literal["all"] = "all"
    point_in_time: str = Field(
        default=(
            "Each match is judged only on what both teams had done earlier in that "
            "league-season; it is added to their records afterwards."
        )
    )
    independence: str = Field(
        default=(
            "Each team in a match is one observation. In the GG table both observations "
            "share one outcome, so its intervals are somewhat narrower than they should be."
        )
    )


class FindingsFile(_ExportModel):
    """findings.json: does a streak make a goal "due"? Rates over completed seasons."""

    schema_version: Literal[1] = SCHEMA_VERSION
    generated_at: AwareDatetime = Field(description="When the file was built, in UTC.")
    seasons: list[str] = Field(description='Completed seasons covered, such as "2010-11".')
    leagues: list[LeagueRef]
    source: Source = Source()
    method: FindingsMethod
    team_rates: TeamRates
    rules: list[RuleFinding]


def _rate_table(table: RateTable) -> TeamRateTable:
    return TeamRateTable(
        condition=table.condition,
        outcome=table.outcome,
        streak=table.streak,
        overall=RateStat.model_validate(table.overall),
        buckets=[
            RateBucket(
                label=b.bucket.label,
                min=b.bucket.min,
                max=b.bucket.max,
                n=b.n,
                hits=b.hits,
                rate=b.rate,
                interval=RateInterval.model_validate(b.interval) if b.interval else None,
            )
            for b in table.buckets
        ],
    )


def _summary(summary: Summary) -> dict[str, object]:
    return {
        "eligible": summary.eligible,
        "selected": summary.selected,
        "hits": summary.hits,
        "rate": summary.hit_rate,
        "interval": summary.interval,
        "baseline_rate": summary.baseline_rate,
    }


def findings_file(findings: Findings, generated_at: dt.datetime) -> FindingsFile:
    """The export model for a Findings result."""
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    rates = findings.team_rates
    return FindingsFile(
        generated_at=generated_at.astimezone(dt.UTC),
        seasons=findings.seasons,
        leagues=[LeagueRef(code=lg, name=lg.display_name) for lg in findings.leagues],
        method=FindingsMethod(min_matches_played=findings.min_matches_played),
        team_rates=TeamRates(
            score_after_blanks=_rate_table(rates.score_after_blanks),
            concede_after_clean_sheets=_rate_table(rates.concede_after_clean_sheets),
            gg_after_ng_runs=_rate_table(rates.gg_after_ng_runs),
        ),
        rules=[
            RuleFinding.model_validate(
                {
                    "id": r.id,
                    "name": r.name,
                    "rule": RuleSpec.model_validate(r.result.rule),
                    "overall": _summary(r.result.overall),
                    "by_season": [
                        {"season": season, **_summary(summary)}
                        for season, summary in r.result.by_season.items()
                    ],
                }
            )
            for r in findings.rules
        ],
    )


def export_findings(
    findings: Findings, out_dir: str | os.PathLike[str], generated_at: dt.datetime
) -> Path:
    """Write findings.json into out_dir. Returns its path."""
    return _write(Path(out_dir) / "findings.json", findings_file(findings, generated_at))


# --- fixtures.json ----------------------------------------------------------------------


class FixturesSource(_ExportModel):
    name: Literal["football-data.org"] = FIXTURES_SOURCE_NAME
    url: Literal["https://www.football-data.org/"] = FIXTURES_SOURCE_URL
    credit: str = FIXTURES_CREDIT
    freshness: str = Field(default=FIXTURES_FRESHNESS, description="How current the times are.")
    note: str = Field(default=SOURCE_NOTE, description="Responsible-gambling note.")


class FixtureWindow(_ExportModel):
    """The match window the fixtures were listed for (ADR-0015)."""

    kind: WindowKind = Field(
        description="weekend: Friday to Monday; midweek: Tuesday to Thursday (London time)."
    )
    start: AwareDatetime = Field(description="First instant of the window, in UTC.")
    end: AwareDatetime = Field(description="End of the window, in UTC; not included.")
    timezone: Literal["Europe/London"] = Field(
        default=TIMEZONE, description="The time zone the window's days are taken in."
    )


class FixtureTeam(_ExportModel):
    """A team, identified across competitions by (league, slug)."""

    league: League = Field(description="The team's own league, which has its stats.")
    slug: Slug
    name: str = Field(description="Our name for the team (football-data.co.uk's).")


class Fixture(_ExportModel):
    """One upcoming match."""

    kickoff: AwareDatetime = Field(description="Kick-off in UTC.")
    status: FixtureStatus = Field(
        description="postponed: not played at this time; listed at its original date."
    )
    time_confirmed: bool = Field(
        description="False while the provider has only a provisional date or time."
    )
    matchday: Positive | None = Field(description="The provider's matchday, if it gives one.")
    home: FixtureTeam
    away: FixtureTeam


class FixtureCompetition(_ExportModel):
    code: League
    name: str
    kind: CompetitionKind
    fixtures: list[Fixture] = Field(description="Sorted by kick-off, then home and away slug.")


class FixturesFile(_ExportModel):
    """fixtures.json: the upcoming fixtures of the current match window."""

    schema_version: Literal[1] = SCHEMA_VERSION
    generated_at: AwareDatetime = Field(description="When the file was built, in UTC.")
    source: FixturesSource = FixturesSource()
    window: FixtureWindow
    competitions: list[FixtureCompetition] = Field(
        description="Every competition listed, even with no fixtures in the window."
    )


def export_fixtures(fixtures: FixturesFile, out_dir: str | os.PathLike[str]) -> Path:
    """Write fixtures.json into out_dir. Returns its path."""
    return _write(Path(out_dir) / "fixtures.json", fixtures)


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
    """Write index.json, leagues/{code}.json and matches/{code}.json for one season.
    Returns the paths written: index.json first, then each league's two files."""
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
        slugs = team_slugs(name for m in matches for name in (m.home_team, m.away_team))
        league_file = _league_file(league, season, matches, slugs)
        relative = f"leagues/{league.value}.json"
        matches_relative = f"matches/{league.value}.json"
        written.append(_write(root / relative, league_file))
        written.append(
            _write(root / matches_relative, _matches_file(league, season, matches, slugs))
        )
        index_leagues.append(
            LeagueIndexEntry(
                code=league,
                name=league.display_name,
                matches=league_file.overview.matches,
                last_date=league_file.overview.last_date,
                file=relative,
                matches_file=matches_relative,
            )
        )
    index = IndexFile(
        season=season,
        generated_at=generated_at.astimezone(dt.UTC),
        leagues=index_leagues,
    )
    written.insert(0, _write(root / "index.json", index))
    return written


def _league_file(
    league: League, season: str, matches: Sequence[Match], slugs: Mapping[str, str]
) -> LeagueFile:
    return LeagueFile(
        league=LeagueRef(code=league, name=league.display_name),
        season=season,
        overview=LeagueOverview.model_validate(league_overview(matches)),
        gg_by_matchday=[MatchdayStats.model_validate(day) for day in gg_by_matchday(matches)],
        teams=[
            _with_slug(TeamStats.model_validate(team), slugs) for team in league_team_stats(matches)
        ],
    )


def _with_slug(team: TeamStats, slugs: Mapping[str, str]) -> TeamStats:
    """The team with its slug, validated (model_copy would skip the slug pattern)."""
    return TeamStats.model_validate({**team.model_dump(), "slug": slugs[team.team]})


def _matches_file(
    league: League, season: str, matches: Sequence[Match], slugs: Mapping[str, str]
) -> MatchesFile:
    return MatchesFile(
        league=LeagueRef(code=league, name=league.display_name),
        season=season,
        matches=[
            MatchRecord(
                date=m.date,
                kickoff=m.kickoff.strftime("%H:%M") if m.kickoff is not None else None,
                matchday=matchday,
                home=MatchSide(slug=slugs[m.home_team], name=m.home_team),
                away=MatchSide(slug=slugs[m.away_team], name=m.away_team),
                home_goals=m.home_goals,
                away_goals=m.away_goals,
                is_gg=m.is_gg,
            )
            for m, matchday in match_matchdays(matches)
        ],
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
    "matches.schema.json": MatchesFile,
    "findings.schema.json": FindingsFile,
    "fixtures.schema.json": FixturesFile,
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
