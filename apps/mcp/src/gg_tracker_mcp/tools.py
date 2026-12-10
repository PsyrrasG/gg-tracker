"""The tools' logic: read the published data and return concise, typed results.

Kept apart from the MCP wiring (server.py) so it can be tested directly against the golden
fixtures. Everything here is read-only and descriptive: runs and droughts say what has
happened, never what will (CLAUDE.md, honesty principle).
"""

from __future__ import annotations

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from gg_tracker_mcp.data import DataStore
from gg_tracker_mcp.teams import match_team
from gg_tracker_stats.export import (
    FindingsFile,
    LeagueFile,
    MatchSide,
    RateInterval,
    RuleFinding,
    RunRecord,
    TeamRateTable,
    TeamStats,
    VenueStats,
)
from gg_tracker_stats.models import League

__all__ = [
    "FINDINGS_URL",
    "MAX_RESULTS",
    "MAX_SCREEN_TEAMS",
    "NOTE",
    "SITE_URL",
    "SortKey",
    "VenueName",
    "findings",
    "gg_by_matchday",
    "league_overview",
    "list_leagues",
    "screen_teams",
    "team_results",
    "team_stats",
]

SITE_URL: Final = "https://psyrrasg.github.io/gg-tracker/"
FINDINGS_URL: Final = f"{SITE_URL}#/findings"
NOTE: Final = (
    "Descriptive statistics, not betting advice. Runs and droughts describe past matches; "
    "they don't predict the next one, and no team is ever 'due'."
)
CREDIT: Final = "Match data: football-data.co.uk."
MAX_SCREEN_TEAMS: Final = 20
MAX_RESULTS: Final = 38

VenueName = Literal["all", "home", "away"]
SortKey = Literal[
    "team",
    "goals_for_per_match",
    "goals_against_per_match",
    "gg_pct",
    "current_run",
    "no_score_streak",
    "no_concede_streak",
]


class _Out(BaseModel):
    model_config = ConfigDict(frozen=True)


# --- list_leagues ----------------------------------------------------------------------


class LeagueSummary(_Out):
    code: League
    name: str
    matches: int
    last_match_date: str


class LeaguesOut(_Out):
    season: str
    data_updated: str
    leagues: list[LeagueSummary]
    source: str = CREDIT


async def list_leagues(store: DataStore) -> LeaguesOut:
    index = await store.index()
    return LeaguesOut(
        season=index.season,
        data_updated=_iso(index.generated_at.isoformat()),
        leagues=[
            LeagueSummary(
                code=e.code, name=e.name, matches=e.matches, last_match_date=e.last_date.isoformat()
            )
            for e in index.leagues
        ],
    )


# --- league_overview -------------------------------------------------------------------


class RunSummary(_Out):
    longest: int
    longest_holders: list[str]
    average: float


class OverviewOut(_Out):
    league: str
    code: League
    season: str
    matches: int
    last_match_date: str
    gg_pct: float
    goals_per_match: float
    over25_pct: float
    home_win_pct: float
    draw_pct: float
    away_win_pct: float
    gg_runs: RunSummary | None
    ng_runs: RunSummary | None
    note: str = NOTE
    source: str = CREDIT


async def league_overview(store: DataStore, league: League) -> OverviewOut:
    data = await store.league(league)
    o = data.overview
    return OverviewOut(
        league=data.league.name,
        code=data.league.code,
        season=data.season,
        matches=o.matches,
        last_match_date=o.last_date.isoformat(),
        gg_pct=_r1(o.gg_pct),
        goals_per_match=round(o.goals_per_match, 2),
        over25_pct=_r1(o.over25_pct),
        home_win_pct=_r1(o.home_win_pct),
        draw_pct=_r1(o.draw_pct),
        away_win_pct=_r1(o.away_win_pct),
        gg_runs=_runs(o.gg_runs),
        ng_runs=_runs(o.ng_runs),
    )


def _runs(record: RunRecord | None) -> RunSummary | None:
    if record is None:
        return None
    return RunSummary(
        longest=record.longest, longest_holders=record.holders, average=round(record.average, 2)
    )


# --- team_stats ------------------------------------------------------------------------


class VenueOut(_Out):
    matches: int
    goals_for: int
    goals_against: int
    goals_for_per_match: float | None
    goals_against_per_match: float | None
    gg: int
    ng: int
    gg_pct: float | None
    current_run: str | None
    last5_newest_first: str
    no_score_streak: int
    no_concede_streak: int


class LastMatchOut(_Out):
    date: str
    venue: str
    opponent: str
    score: str


class TeamOut(_Out):
    team: str
    league: str
    season: str
    all: VenueOut
    home: VenueOut
    away: VenueOut
    last_match: LastMatchOut
    team_page: str | None
    note: str = NOTE


async def team_stats(store: DataStore, league: League, team: str) -> TeamOut:
    data = await store.league(league)
    t = _find(data, team)
    last = t.last_match
    return TeamOut(
        team=t.team,
        league=data.league.name,
        season=data.season,
        all=_venue(t.all),
        home=_venue(t.home),
        away=_venue(t.away),
        last_match=LastMatchOut(
            date=last.date.isoformat(),
            venue=last.venue.value,
            opponent=last.opponent,
            score=f"{last.goals_for}-{last.goals_against}",
        ),
        team_page=_team_page(data, t),
    )


def _venue(v: VenueStats) -> VenueOut:
    return VenueOut(
        matches=v.matches,
        goals_for=v.goals_for,
        goals_against=v.goals_against,
        goals_for_per_match=_r2(v.goals_for_per_match),
        goals_against_per_match=_r2(v.goals_against_per_match),
        gg=v.gg,
        ng=v.ng,
        gg_pct=None if v.gg_pct is None else _r1(v.gg_pct),
        current_run=_run_label(v),
        last5_newest_first=" ".join(o.value for o in v.last5),
        no_score_streak=v.no_score_streak,
        no_concede_streak=v.no_concede_streak,
    )


# --- screen_teams ----------------------------------------------------------------------


class ScreenRow(_Out):
    team: str
    matches: int
    goals_for_per_match: float | None
    goals_against_per_match: float | None
    gg_pct: float | None
    current_run: str | None
    no_score_streak: int
    no_concede_streak: int


class ScreenOut(_Out):
    league: str
    season: str
    venue: VenueName
    filters: dict[str, float | int | str]
    matched: int
    shown: int
    teams: list[ScreenRow]
    note: str = NOTE


async def screen_teams(
    store: DataStore,
    league: League,
    *,
    venue: VenueName = "all",
    min_goals_for_per_match: float | None = None,
    max_goals_for_per_match: float | None = None,
    min_goals_against_per_match: float | None = None,
    max_goals_against_per_match: float | None = None,
    min_gg_pct: float | None = None,
    max_gg_pct: float | None = None,
    current_run: Literal["GG", "NG"] | None = None,
    min_run_length: int = 1,
    min_no_score_streak: int | None = None,
    min_no_concede_streak: int | None = None,
    sort_by: SortKey = "team",
    limit: int = MAX_SCREEN_TEAMS,
) -> ScreenOut:
    data = await store.league(league)
    filters: dict[str, float | int | str] = {
        k: v
        for k, v in {
            "min_goals_for_per_match": min_goals_for_per_match,
            "max_goals_for_per_match": max_goals_for_per_match,
            "min_goals_against_per_match": min_goals_against_per_match,
            "max_goals_against_per_match": max_goals_against_per_match,
            "min_gg_pct": min_gg_pct,
            "max_gg_pct": max_gg_pct,
            "current_run": current_run,
            "min_run_length": min_run_length if current_run else None,
            "min_no_score_streak": min_no_score_streak,
            "min_no_concede_streak": min_no_concede_streak,
        }.items()
        if v is not None
    }

    def keep(t: TeamStats) -> bool:
        v = getattr(t, venue)
        assert isinstance(v, VenueStats)
        checks = [
            _at_least(v.goals_for_per_match, min_goals_for_per_match),
            _at_most(v.goals_for_per_match, max_goals_for_per_match),
            _at_least(v.goals_against_per_match, min_goals_against_per_match),
            _at_most(v.goals_against_per_match, max_goals_against_per_match),
            _at_least(v.gg_pct, min_gg_pct),
            _at_most(v.gg_pct, max_gg_pct),
            min_no_score_streak is None or v.no_score_streak >= min_no_score_streak,
            min_no_concede_streak is None or v.no_concede_streak >= min_no_concede_streak,
        ]
        if current_run is not None:
            run = v.current_run
            checks.append(
                run is not None and run.kind.value == current_run and run.length >= min_run_length
            )
        return all(checks)

    rows = [_screen_row(t, venue) for t in data.teams if keep(t)]
    rows = _sorted(rows, sort_by)
    cap = max(1, min(limit, MAX_SCREEN_TEAMS))
    return ScreenOut(
        league=data.league.name,
        season=data.season,
        venue=venue,
        filters=filters,
        matched=len(rows),
        shown=min(len(rows), cap),
        teams=rows[:cap],
    )


def _screen_row(t: TeamStats, venue: VenueName) -> ScreenRow:
    v = getattr(t, venue)
    assert isinstance(v, VenueStats)
    return ScreenRow(
        team=t.team,
        matches=v.matches,
        goals_for_per_match=_r2(v.goals_for_per_match),
        goals_against_per_match=_r2(v.goals_against_per_match),
        gg_pct=None if v.gg_pct is None else _r1(v.gg_pct),
        current_run=_run_label(v),
        no_score_streak=v.no_score_streak,
        no_concede_streak=v.no_concede_streak,
    )


def _sorted(rows: list[ScreenRow], key: SortKey) -> list[ScreenRow]:
    """Team A-Z, or the chosen figure high to low (missing values last, then by team)."""
    by_team = sorted(rows, key=lambda r: r.team.casefold())
    if key == "team":
        return by_team

    def value(r: ScreenRow) -> float:
        if key == "current_run":
            if r.current_run is None:
                return float("-inf")
            return float(r.current_run.split()[1])
        raw = getattr(r, key)
        return float("-inf") if raw is None else float(raw)

    return sorted(by_team, key=value, reverse=True)


def _at_least(value: float | None, bound: float | None) -> bool:
    return bound is None or (value is not None and value >= bound)


def _at_most(value: float | None, bound: float | None) -> bool:
    return bound is None or (value is not None and value <= bound)


# --- gg_by_matchday --------------------------------------------------------------------


class MatchdayOut(_Out):
    matchday: int
    matches: int
    gg: int
    gg_pct: float
    complete: bool


class MatchdaysOut(_Out):
    league: str
    season: str
    season_gg_pct: float
    matchdays: list[MatchdayOut]
    note: str = (
        "Matchdays are derived from each team's game count; an incomplete matchday is one "
        "where not every team has played that many games yet."
    )


async def gg_by_matchday(store: DataStore, league: League) -> MatchdaysOut:
    data = await store.league(league)
    return MatchdaysOut(
        league=data.league.name,
        season=data.season,
        season_gg_pct=_r1(data.overview.gg_pct),
        matchdays=[
            MatchdayOut(
                matchday=d.matchday,
                matches=d.matches,
                gg=d.gg,
                gg_pct=_r1(d.gg_pct),
                complete=d.complete,
            )
            for d in data.gg_by_matchday
        ],
    )


# --- team_results ----------------------------------------------------------------------


class ResultOut(_Out):
    date: str
    matchday: int
    venue: Literal["home", "away"]
    opponent: str
    score: str
    result: Literal["W", "D", "L"]
    outcome: Literal["GG", "NG"]


class ResultsOut(_Out):
    team: str
    league: str
    season: str
    played: int
    shown: int
    results_newest_first: list[ResultOut]
    note: str = NOTE


async def team_results(store: DataStore, league: League, team: str, last_n: int = 10) -> ResultsOut:
    data = await store.league(league)
    t = _find(data, team)
    matches = await store.matches(league)
    played: list[ResultOut] = []
    for m in matches.matches:
        if _is(m.home, t):
            venue: Literal["home", "away"] = "home"
            gf, ga, opponent = m.home_goals, m.away_goals, m.away.name
        elif _is(m.away, t):
            venue = "away"
            gf, ga, opponent = m.away_goals, m.home_goals, m.home.name
        else:
            continue
        played.append(
            ResultOut(
                date=m.date.isoformat(),
                matchday=m.matchday,
                venue=venue,
                opponent=opponent,
                score=f"{gf}-{ga}",
                result="W" if gf > ga else "D" if gf == ga else "L",
                outcome="GG" if m.is_gg else "NG",
            )
        )
    newest = played[::-1]
    cap = max(1, min(last_n, MAX_RESULTS))
    return ResultsOut(
        team=t.team,
        league=data.league.name,
        season=data.season,
        played=len(played),
        shown=min(len(newest), cap),
        results_newest_first=newest[:cap],
    )


def _is(side: MatchSide, team: TeamStats) -> bool:
    return side.slug == team.slug if team.slug else side.name == team.team


# --- findings --------------------------------------------------------------------------


class RateOut(_Out):
    label: str
    observations: int
    rate_pct: float | None
    interval_95_pct: tuple[float, float] | None


class StreakTableOut(_Out):
    question: str
    teams: str
    outcome: str
    streak: str
    by_streak_length: list[RateOut]


class RuleOut(_Out):
    rule: str
    matches_selected: int
    gg_rate_pct: float | None
    interval_95_pct: tuple[float, float] | None
    baseline_gg_pct: float | None
    seasons_above_baseline: str


class FindingsOut(_Out):
    question: str
    answer: str
    season_averages: str
    seasons: str
    leagues: list[str]
    eligible_matches: int
    streak_tables: list[StreakTableOut]
    rules: list[RuleOut]
    method: str
    page: str = FINDINGS_URL
    note: str = NOTE


TABLE_QUESTIONS: Final = {
    "score_after_blanks": "Do teams score more often after matches without scoring?",
    "concede_after_clean_sheets": "Do teams concede more often after clean sheets?",
    "gg_after_ng_runs": "Is GG more likely after a run of NG matches?",
}


async def findings(store: DataStore) -> FindingsOut:
    f = await store.findings()
    due, averages = verdict(f)
    baseline = next((r for r in f.rules if r.id == "baseline"), None)
    tables = {
        "score_after_blanks": f.team_rates.score_after_blanks,
        "concede_after_clean_sheets": f.team_rates.concede_after_clean_sheets,
        "gg_after_ng_runs": f.team_rates.gg_after_ng_runs,
    }
    span = f"{f.seasons[0]} to {f.seasons[-1]}" if f.seasons else "none"
    return FindingsOut(
        question='Is a goal ever "due" after a team fails to score, keeps clean sheets, or '
        "plays a run of NG matches?",
        answer=(
            "Not clearly. One pattern points the 'due' way; read it as a past pattern, not a "
            "prediction."
            if due
            else "No. A team's recent blanks, clean sheets or NG runs made no useful "
            "difference to what happened next."
        ),
        season_averages=(
            "Season averages (both teams scoring and conceding steadily) did pick out matches "
            "that ended GG more often than the baseline."
            if averages
            else "Season averages didn't clearly beat the baseline either."
        ),
        seasons=f"{len(f.seasons)} completed seasons, {span}",
        leagues=[lg.name for lg in f.leagues],
        eligible_matches=baseline.overall.eligible if baseline else 0,
        streak_tables=[_table(TABLE_QUESTIONS[key], table) for key, table in tables.items()],
        rules=[_rule(r) for r in f.rules],
        method=(
            f"Only matches where both teams had played at least {f.method.min_matches_played} "
            f"games that season. {f.method.point_in_time} Intervals are Wilson 95 %."
        ),
    )


def verdict(f: FindingsFile) -> tuple[bool, bool]:
    """(due, averages), exactly as the site's findings page decides them.

    due: a streak bucket is clearly above its 0 bucket in any table, or the after-a-blank
    rule is clearly above the baseline. averages: the season-averages rule is clearly above
    the baseline. "Clearly" means a higher rate with non-overlapping 95 % intervals.
    """
    tables = [
        f.team_rates.score_after_blanks,
        f.team_rates.concede_after_clean_sheets,
        f.team_rates.gg_after_ng_runs,
    ]
    due_in_tables = any(
        any(
            _clearly_above(b.rate, b.interval, t.buckets[0].rate, t.buckets[0].interval)
            for b in t.buckets[1:]
        )
        for t in tables
        if t.buckets
    )
    rules = {r.id: r.overall for r in f.rules}
    base, blank, avg = (
        rules.get("baseline"),
        rules.get("after_a_blank"),
        rules.get("season_averages"),
    )
    blank_due = bool(
        base and blank and _clearly_above(blank.rate, blank.interval, base.rate, base.interval)
    )
    averages = bool(
        base and avg and _clearly_above(avg.rate, avg.interval, base.rate, base.interval)
    )
    return due_in_tables or blank_due, averages


def _clearly_above(
    rate: float | None,
    interval: RateInterval | None,
    ref_rate: float | None,
    ref_interval: RateInterval | None,
) -> bool:
    if rate is None or interval is None or ref_rate is None or ref_interval is None:
        return False
    overlaps = interval.low <= ref_interval.high and ref_interval.low <= interval.high
    return rate > ref_rate and not overlaps


def _table(question: str, t: TeamRateTable) -> StreakTableOut:
    return StreakTableOut(
        question=question,
        teams=t.condition,
        outcome=t.outcome,
        streak=t.streak,
        by_streak_length=[
            RateOut(
                label=b.label,
                observations=b.n,
                rate_pct=_pct(b.rate),
                interval_95_pct=_interval(b.interval),
            )
            for b in t.buckets
        ],
    )


def _rule(r: RuleFinding) -> RuleOut:
    seasons = [s for s in r.by_season if s.rate is not None and s.baseline_rate is not None]
    above = sum(1 for s in seasons if (s.rate or 0) > (s.baseline_rate or 0))
    return RuleOut(
        rule=r.name,
        matches_selected=r.overall.selected,
        gg_rate_pct=_pct(r.overall.rate),
        interval_95_pct=_interval(r.overall.interval),
        baseline_gg_pct=_pct(r.overall.baseline_rate),
        seasons_above_baseline=(
            "n/a (this is the baseline)" if r.id == "baseline" else f"{above} of {len(seasons)}"
        ),
    )


# --- helpers ---------------------------------------------------------------------------


def _find(data: LeagueFile, team: str) -> TeamStats:
    names = [t.team for t in data.teams]
    slugs = [t.slug for t in data.teams]
    return data.teams[match_team(team, names, slugs, data.league.name)]


def _team_page(data: LeagueFile, t: TeamStats) -> str | None:
    return f"{SITE_URL}#/league/{data.league.code.value}/team/{t.slug}" if t.slug else None


def _run_label(v: VenueStats) -> str | None:
    return None if v.current_run is None else f"{v.current_run.kind.value} {v.current_run.length}"


def _iso(text: str) -> str:
    return text.replace("+00:00", "Z")


def _r1(x: float) -> float:
    return round(x, 1)


def _r2(x: float | None) -> float | None:
    return None if x is None else round(x, 2)


def _pct(rate: float | None) -> float | None:
    return None if rate is None else round(rate * 100, 1)


def _interval(i: RateInterval | None) -> tuple[float, float] | None:
    return None if i is None else (round(i.low * 100, 1), round(i.high * 100, 1))
