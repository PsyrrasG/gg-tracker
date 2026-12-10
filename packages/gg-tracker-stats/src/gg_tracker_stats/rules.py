"""The rules the findings compare, as package data.

`docs/examples/rule-*.json` hold the same rules for the `backtest` CLI; a test keeps
them identical. See docs/adr/0004-backtest-methodology.md.
"""

from typing import Final

from gg_tracker_stats.backtest import Rule, SideRule, StreakRange

__all__ = ["AFTER_A_BLANK", "BASELINE", "GA_ABOVE", "GF_ABOVE", "SEASON_AVERAGES"]

GF_ABOVE: Final = 1.5
"""Season-average threshold for goals scored per match (strictly greater than)."""

GA_ABOVE: Final = 0.5
"""Season-average threshold for goals conceded per match (strictly greater than)."""

BASELINE: Final = Rule()
"""Picks every eligible match: the GG rate to beat."""

SEASON_AVERAGES: Final = Rule(
    home=SideRule(gf_per_match_above=GF_ABOVE, ga_per_match_above=GA_ABOVE),
    away=SideRule(gf_per_match_above=GF_ABOVE, ga_per_match_above=GA_ABOVE),
)
"""Both teams score and concede often on average this season."""

AFTER_A_BLANK: Final = Rule(home=SideRule(no_score_streak=StreakRange(min=1)))
"""The home team failed to score in its last match: the "due a goal" idea."""
