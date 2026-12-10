"""Backtest simple selection rules for GG against past seasons.

A rule picks matches from what each team had done *before* kick-off in that
league-season. The backtest then reports how often the picked matches ended GG, with a
Wilson 95 % interval, next to the GG rate of every eligible match (the baseline).

This is a historical, descriptive check. A rule that did well in the past is not a
prediction, and a hit rate above the break-even odds is not a recommendation to bet:
the backtest knows nothing about the odds that were really on offer. See
docs/adr/0004-backtest-methodology.md.

Rates here are proportions from 0 to 1, unlike the percentages in stats/.

Data source: football-data.co.uk (https://www.football-data.co.uk/).
"""

import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from gg_tracker_stats.models import League, Match
from gg_tracker_stats.stats.team import Outcome, ViewStats, chronological, team_stats

__all__ = [
    "Z_95",
    "BacktestResult",
    "Decision",
    "Interval",
    "Rule",
    "SideRule",
    "StreakRange",
    "Summary",
    "evaluate_season",
    "run_backtest",
    "wilson_interval",
]

Z_95 = 1.959963984540054
"""The two-sided 95 % quantile of the standard normal distribution."""

Count = Annotated[int, Field(ge=0)]
Rate = Annotated[float, Field(ge=0, le=1)]


class StreakRange(BaseModel, frozen=True, extra="forbid"):
    """An inclusive range for a streak length. Leave an end as None to leave it open."""

    min: Count | None = None
    max: Count | None = None

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"min ({self.min}) must not exceed max ({self.max})")
        return self

    def contains(self, value: int) -> bool:
        return (self.min is None or value >= self.min) and (self.max is None or value <= self.max)


class SideRule(BaseModel, frozen=True, extra="forbid"):
    """Conditions on one side's record before kick-off. None means no condition."""

    gf_per_match_above: float | None = Field(
        default=None, description="Goals scored per match must be strictly greater than this."
    )
    ga_per_match_above: float | None = Field(
        default=None, description="Goals conceded per match must be strictly greater than this."
    )
    no_score_streak: StreakRange | None = Field(
        default=None, description="Latest consecutive matches without scoring, inclusive range."
    )
    no_concede_streak: StreakRange | None = Field(
        default=None, description="Latest consecutive matches without conceding, inclusive range."
    )
    ng_run_min: Annotated[int, Field(ge=1)] | None = Field(
        default=None, description="Current run must be NG and at least this long."
    )

    def accepts(self, view: ViewStats) -> bool:
        """Whether a team's record (with at least one match) meets every set condition."""
        gf, ga = view.goals_for_per_match, view.goals_against_per_match
        if self.gf_per_match_above is not None and not (
            gf is not None and gf > self.gf_per_match_above
        ):
            return False
        if self.ga_per_match_above is not None and not (
            ga is not None and ga > self.ga_per_match_above
        ):
            return False
        if self.no_score_streak is not None and not self.no_score_streak.contains(
            view.no_score_streak
        ):
            return False
        if self.no_concede_streak is not None and not self.no_concede_streak.contains(
            view.no_concede_streak
        ):
            return False
        run = view.current_run
        return self.ng_run_min is None or (
            run is not None and run.kind is Outcome.NG and run.length >= self.ng_run_min
        )


class Rule(BaseModel, frozen=True, extra="forbid"):
    """Which matches to pick, from each side's record before kick-off."""

    min_matches_played: Annotated[int, Field(ge=1)] = Field(
        default=5,
        description="Both teams need at least this many earlier matches (in the chosen view).",
    )
    view: Literal["all", "venue"] = Field(
        default="all",
        description=(
            '"all": every earlier match. "venue": the home team\'s earlier home matches and '
            "the away team's earlier away matches."
        ),
    )
    home: SideRule = SideRule()
    away: SideRule = SideRule()
    target: Literal[Outcome.GG] = Outcome.GG


class Decision(BaseModel, frozen=True, extra="forbid"):
    """What a rule made of one match."""

    match: Match
    eligible: bool = Field(description="Both teams had played enough earlier matches.")
    selected: bool = Field(description="Eligible and every condition held.")
    hit: bool = Field(description="Selected and the match ended with the target outcome.")


class Interval(BaseModel, frozen=True, extra="forbid"):
    low: Rate
    high: Rate


class Summary(BaseModel, frozen=True, extra="forbid"):
    eligible: Count
    selected: Count
    hits: Count
    hit_rate: Rate | None = Field(description="hits / selected; None if nothing was selected.")
    interval: Interval | None = Field(description="Wilson 95 % interval for the hit rate.")
    baseline_rate: Rate | None = Field(
        description="Target rate over all eligible matches; None if none were eligible."
    )
    break_even_odds: float | None = Field(
        description=(
            "Decimal odds at which backing every selection would have broken even "
            "(1 / hit_rate). Not an estimate of the odds that were really available."
        )
    )


class BacktestResult(BaseModel, frozen=True, extra="forbid"):
    rule: Rule
    overall: Summary
    by_league: dict[League, Summary]
    by_season: dict[str, Summary]


def wilson_interval(hits: int, n: int, z: float = Z_95) -> Interval:
    """Wilson score interval for a proportion of hits out of n trials."""
    if n < 1:
        raise ValueError("the interval needs at least one trial")
    if not 0 <= hits <= n:
        raise ValueError(f"hits must be between 0 and n, got {hits} of {n}")
    p = hits / n
    z2 = z * z
    denominator = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denominator
    # Exactly 0 (no hits) or 1 (all hits) in exact arithmetic; floating point can miss by
    # about 1e-17, which would put the interval just outside the rate itself.
    low = 0.0 if hits == 0 else max(0.0, centre - half)
    high = 1.0 if hits == n else min(1.0, centre + half)
    return Interval(low=low, high=high)


def evaluate_season(matches: Sequence[Match], rule: Rule) -> list[Decision]:
    """Apply a rule to each match of one league-season, in date then kickoff order.

    Each team's record is built only from its matches before the one being judged.
    """
    _check_one_league_season(matches)
    history: defaultdict[str, list[Match]] = defaultdict(list)
    decisions: list[Decision] = []
    for match in chronological(matches):
        home = _record(history[match.home_team], match.home_team, rule, "home")
        away = _record(history[match.away_team], match.away_team, rule, "away")
        eligible = (
            home is not None
            and away is not None
            and home.matches >= rule.min_matches_played
            and away.matches >= rule.min_matches_played
        )
        selected = (
            eligible
            and home is not None
            and away is not None
            and rule.home.accepts(home)
            and rule.away.accepts(away)
        )
        decisions.append(
            Decision(
                match=match,
                eligible=eligible,
                selected=selected,
                hit=selected and _outcome(match) is rule.target,
            )
        )
        history[match.home_team].append(match)
        history[match.away_team].append(match)
    return decisions


def run_backtest(matches_by_season: Sequence[Sequence[Match]], rule: Rule) -> BacktestResult:
    """Backtest a rule over several league-seasons, each given as its own list of matches."""
    seen: set[tuple[League, str]] = set()
    decisions: list[Decision] = []
    for season in matches_by_season:
        if not season:
            continue
        key = (season[0].league, season[0].season)
        if key in seen:
            raise ValueError(f"{key[0].value} {key[1]} was given more than once")
        seen.add(key)
        decisions.extend(evaluate_season(season, rule))

    by_league: defaultdict[League, list[Decision]] = defaultdict(list)
    by_season: defaultdict[str, list[Decision]] = defaultdict(list)
    for d in decisions:
        by_league[d.match.league].append(d)
        by_season[d.match.season].append(d)
    return BacktestResult(
        rule=rule,
        overall=_summarise(decisions, rule),
        by_league={k: _summarise(v, rule) for k, v in sorted(by_league.items())},
        by_season={k: _summarise(v, rule) for k, v in sorted(by_season.items())},
    )


def _record(
    earlier: Sequence[Match], team: str, rule: Rule, side: Literal["home", "away"]
) -> ViewStats | None:
    """A team's record before kick-off in the rule's view, or None if it has none."""
    if not earlier:
        return None
    stats = team_stats(earlier, team)
    if rule.view == "all":
        return stats.all
    return stats.home if side == "home" else stats.away


def _summarise(decisions: Iterable[Decision], rule: Rule) -> Summary:
    eligible = [d for d in decisions if d.eligible]
    selected = sum(d.selected for d in eligible)
    hits = sum(d.hit for d in eligible)
    on_target = sum(_outcome(d.match) is rule.target for d in eligible)
    hit_rate = hits / selected if selected else None
    return Summary(
        eligible=len(eligible),
        selected=selected,
        hits=hits,
        hit_rate=hit_rate,
        interval=wilson_interval(hits, selected) if selected else None,
        baseline_rate=on_target / len(eligible) if eligible else None,
        break_even_odds=1 / hit_rate if hit_rate else None,
    )


def _outcome(match: Match) -> Outcome:
    return Outcome.GG if match.is_gg else Outcome.NG


def _check_one_league_season(matches: Sequence[Match]) -> None:
    if len({(m.league, m.season) for m in matches}) > 1:
        raise ValueError("matches must all come from one league and season")
