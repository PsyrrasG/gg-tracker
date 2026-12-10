"""Findings on "is a goal ever due?", from completed seasons.

Two kinds of evidence, both point-in-time (each match is judged only on what the teams
had done earlier in that league-season, as in backtest.py and ADR-0004):

- **Team rates.** For every team in every eligible match, how often it scored (or
  conceded, or the match ended GG) after a given streak: 0, 1, 2+ matches without
  scoring, 0, 1, 2+ clean sheets, or an NG run of 0 to 4+.
- **Rule comparison.** The baseline, the season-averages rule and the after-a-blank
  rule, run through `backtest.run_backtest`.

A match is eligible when both teams have at least `min_matches_played` earlier matches,
the same set the backtest uses. Each team in a match is one observation. In the GG table
both teams' observations share one outcome, so its intervals are somewhat narrower than
they should be (docs/adr/0008-findings.md).

These are descriptive rates from past seasons, not predictions. Rates are proportions
from 0 to 1.

Data source: football-data.co.uk (https://www.football-data.co.uk/).
"""

from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Annotated, Final

from pydantic import BaseModel, Field

from gg_tracker_stats.backtest import BacktestResult, Interval, Rule, run_backtest, wilson_interval
from gg_tracker_stats.models import League, Match
from gg_tracker_stats.rules import AFTER_A_BLANK, BASELINE, GA_ABOVE, GF_ABOVE, SEASON_AVERAGES
from gg_tracker_stats.stats.team import Outcome, ViewStats, chronological, team_stats

__all__ = [
    "MIN_MATCHES_PLAYED",
    "Bucket",
    "BucketRate",
    "Findings",
    "RateStat",
    "RateTable",
    "RuleFinding",
    "TeamRates",
    "findings",
    "rule_comparison",
    "team_rates",
]

MIN_MATCHES_PLAYED: Final = 5
"""Earlier matches both teams need, as in the backtest's default rule."""

Count = Annotated[int, Field(ge=0)]


class Bucket(BaseModel, frozen=True, extra="forbid"):
    """An inclusive streak range; max None means "or more"."""

    label: str
    min: Count
    max: Count | None

    def contains(self, value: int) -> bool:
        return value >= self.min and (self.max is None or value <= self.max)


def _buckets(*edges: int) -> tuple[Bucket, ...]:
    """Single values for each edge but the last, which is open: 0, 1, 2+."""
    *singles, last = edges
    return (
        *(Bucket(label=str(v), min=v, max=v) for v in singles),
        Bucket(label=f"{last}+", min=last, max=None),
    )


STREAK_BUCKETS: Final = _buckets(0, 1, 2)
NG_RUN_BUCKETS: Final = _buckets(0, 1, 2, 3, 4)


class RateStat(BaseModel, frozen=True, extra="forbid"):
    n: Count = Field(description="Observations: a team in a match.")
    hits: Count
    rate: Annotated[float, Field(ge=0, le=1)] | None = Field(
        description="hits / n; None if n is 0."
    )
    interval: Interval | None = Field(description="Wilson 95 % interval; None if n is 0.")


class BucketRate(RateStat, frozen=True, extra="forbid"):
    bucket: Bucket


class RateTable(BaseModel, frozen=True, extra="forbid"):
    """How often an outcome followed each streak length, for teams meeting a condition."""

    condition: str
    outcome: str
    streak: str
    overall: RateStat
    buckets: list[BucketRate]


class TeamRates(BaseModel, frozen=True, extra="forbid"):
    score_after_blanks: RateTable
    concede_after_clean_sheets: RateTable
    gg_after_ng_runs: RateTable


class RuleFinding(BaseModel, frozen=True, extra="forbid"):
    id: str
    name: str
    result: BacktestResult


class Findings(BaseModel, frozen=True, extra="forbid"):
    seasons: list[str] = Field(description="Seasons covered, oldest first.")
    leagues: list[League]
    min_matches_played: int
    team_rates: TeamRates
    rules: list[RuleFinding]


# --- Team rates ---------------------------------------------------------------------


@dataclass(frozen=True)
class _Observation:
    """One team in one eligible match: its record before kick-off and what happened."""

    record: ViewStats
    scored: bool
    conceded: bool
    gg: bool


def _observations(season: Sequence[Match], min_matches: int) -> Iterator[_Observation]:
    """Each eligible match of one league-season, once per team, judged before it's added."""
    history: defaultdict[str, list[Match]] = defaultdict(list)
    for match in chronological(season):
        records = {
            team: team_stats(history[team], team).all if history[team] else None
            for team in (match.home_team, match.away_team)
        }
        home, away = records[match.home_team], records[match.away_team]
        if (
            home is not None
            and away is not None
            and home.matches >= min_matches
            and away.matches >= min_matches
        ):
            yield _Observation(home, match.home_goals > 0, match.away_goals > 0, match.is_gg)
            yield _Observation(away, match.away_goals > 0, match.home_goals > 0, match.is_gg)
        history[match.home_team].append(match)
        history[match.away_team].append(match)


def _stat(hits: int, n: int) -> RateStat:
    return RateStat(
        n=n,
        hits=hits,
        rate=hits / n if n else None,
        interval=wilson_interval(hits, n) if n else None,
    )


@dataclass(frozen=True)
class _TableSpec:
    condition: str
    outcome: str
    streak: str
    buckets: tuple[Bucket, ...]
    keep: Callable[[ViewStats], bool]
    streak_of: Callable[[ViewStats], int]
    hit: Callable[[_Observation], bool]


def _ng_run(record: ViewStats) -> int:
    """The current NG run's length; 0 when the latest match was GG."""
    run = record.current_run
    return run.length if run is not None and run.kind is Outcome.NG else 0


_SPECS: Final = {
    "score_after_blanks": _TableSpec(
        condition=f"Teams averaging more than {GF_ABOVE} goals scored per match before kick-off",
        outcome="scored at least once",
        streak="matches in a row without scoring",
        buckets=STREAK_BUCKETS,
        keep=lambda r: r.goals_for_per_match is not None and r.goals_for_per_match > GF_ABOVE,
        streak_of=lambda r: r.no_score_streak,
        hit=lambda o: o.scored,
    ),
    "concede_after_clean_sheets": _TableSpec(
        condition=(
            f"Teams averaging more than {GA_ABOVE} goals conceded per match before kick-off"
        ),
        outcome="conceded at least once",
        streak="matches in a row without conceding",
        buckets=STREAK_BUCKETS,
        keep=lambda r: (
            r.goals_against_per_match is not None and r.goals_against_per_match > GA_ABOVE
        ),
        streak_of=lambda r: r.no_concede_streak,
        hit=lambda o: o.conceded,
    ),
    "gg_after_ng_runs": _TableSpec(
        condition="Every team in an eligible match",
        outcome="the match ended GG (both teams scored)",
        streak="matches in a row that ended NG (0: the last match was GG)",
        buckets=NG_RUN_BUCKETS,
        keep=lambda r: True,
        streak_of=_ng_run,
        hit=lambda o: o.gg,
    ),
}


def _table(spec: _TableSpec, observations: Sequence[_Observation]) -> RateTable:
    kept = [o for o in observations if spec.keep(o.record)]
    buckets = []
    for bucket in spec.buckets:
        inside = [o for o in kept if bucket.contains(spec.streak_of(o.record))]
        stat = _stat(sum(spec.hit(o) for o in inside), len(inside))
        buckets.append(BucketRate(bucket=bucket, **stat.model_dump()))
    return RateTable(
        condition=spec.condition,
        outcome=spec.outcome,
        streak=spec.streak,
        overall=_stat(sum(spec.hit(o) for o in kept), len(kept)),
        buckets=buckets,
    )


def team_rates(
    matches_by_season: Sequence[Sequence[Match]], min_matches_played: int = MIN_MATCHES_PLAYED
) -> TeamRates:
    """Team-level rates after each streak length, over several league-seasons."""
    _check_seasons(matches_by_season)
    observations = [
        obs for season in matches_by_season for obs in _observations(season, min_matches_played)
    ]
    return TeamRates.model_validate(
        {name: _table(spec, observations) for name, spec in _SPECS.items()}
    )


# --- Rule comparison ------------------------------------------------------------------

RULES: Final[tuple[tuple[str, str, Rule], ...]] = (
    ("baseline", "Every eligible match", BASELINE),
    (
        "season_averages",
        f"Both teams average more than {GF_ABOVE} goals scored and {GA_ABOVE} conceded",
        SEASON_AVERAGES,
    ),
    ("after_a_blank", "The home team failed to score in its last match", AFTER_A_BLANK),
)


def rule_comparison(matches_by_season: Sequence[Sequence[Match]]) -> list[RuleFinding]:
    """The baseline, season-averages and after-a-blank rules over the same seasons."""
    return [
        RuleFinding(id=rule_id, name=name, result=run_backtest(matches_by_season, rule))
        for rule_id, name, rule in RULES
    ]


# --- Everything -----------------------------------------------------------------------


def findings(matches_by_season: Sequence[Sequence[Match]]) -> Findings:
    """Team rates and the rule comparison over completed league-seasons."""
    _check_seasons(matches_by_season)
    seasons = sorted({s[0].season for s in matches_by_season if s})
    leagues = sorted({s[0].league for s in matches_by_season if s}, key=list(League).index)
    return Findings(
        seasons=seasons,
        leagues=leagues,
        min_matches_played=MIN_MATCHES_PLAYED,
        team_rates=team_rates(matches_by_season),
        rules=rule_comparison(matches_by_season),
    )


def _check_seasons(matches_by_season: Sequence[Sequence[Match]]) -> None:
    if not any(matches_by_season):
        raise ValueError("findings need at least one league-season with matches")
    seen: set[tuple[League, str]] = set()
    for season in matches_by_season:
        keys = {(m.league, m.season) for m in season}
        if len(keys) > 1:
            raise ValueError("each league-season must be given as its own list")
        for key in keys:
            if key in seen:
                raise ValueError(f"{key[0].value} {key[1]} was given more than once")
            seen.add(key)
