# ADR-0004: Backtest methodology

- **Status:** Accepted
- **Date:** 2026-12-08

> Related: [ADR-0003](0003-matchday-derivation.md) (match order within a season).

## Context

gg-tracker's honesty principle rests on a claim: "a team is due a goal after a blank"
predicts nothing about GG, while season averages carry some signal. That claim needs to
be reproducible from our own code, not quoted from an earlier one-off analysis.

Backtests of betting-style rules go wrong in well-known ways. They leak future
information into past decisions, report a hit rate without saying how uncertain it is,
compare it with the wrong baseline, or imply a profit that depends on odds the data
doesn't contain. This ADR fixes how `gg_tracker_stats.backtest` avoids each of these.

## Decision

### Point-in-time features

- Each league-season is processed on its own. Every team's record starts empty at the
  start of the season.
- Matches are walked in date then kickoff order (`stats.team.chronological`; a missing
  kickoff sorts first and ties keep file order).
- A match is judged on each team's record built **only from that team's earlier matches
  in that league-season**. The match is added to the records only after it is judged,
  so it never sees itself or anything later.
- The record is the same `TeamStats` the site shows (`stats.team.team_stats`): goals for
  and against per match, no-score and no-concede streaks, and the current GG/NG run.
  Backtest features and published stats can't drift apart.
- A rule chooses the **view**: `all` uses every earlier match, and `venue` uses the home
  team's earlier home matches and the away team's earlier away matches.
- A Hypothesis property checks that appending later matches never changes any earlier
  decision.

### Rules

- Average thresholds are **strictly greater than** (`gf_per_match_above`,
  `ga_per_match_above`). The name says so because averages such as 1.5 come up often.
- Streak conditions are inclusive ranges. `ng_run_min` needs a current NG run of at
  least that length.
- The target is GG only for now. Rules are Pydantic models and round-trip through JSON,
  so a result always carries the exact rule that produced it.

### Eligibility

- A match is **eligible** when both teams have at least `min_matches_played` earlier
  matches in the chosen view (default 5). Early-season averages over one or two games
  are mostly noise, and a team with no earlier match has no record at all.
- The **baseline** is the GG rate over the **same eligible matches**. A rule is
  compared with what simply picking every eligible match would have given, not with a
  league-wide figure that includes the first weeks.

### Uncertainty

- Each hit rate comes with a **Wilson 95 % score interval**. Unlike the normal
  approximation (p ± 1.96·√(p(1−p)/n)), it stays inside [0, 1], doesn't collapse to
  zero width at 0 % or 100 %, and has close to its stated coverage for the small samples
  narrow rules produce.
- Results are also broken down by league and by season, so one league or one unusual
  season can't hide behind the total.

### Break-even odds

- `break_even_odds = 1 / hit_rate`: the decimal odds at which backing every selection at
  the same stake would have come out level. It is a property of the hit rate, not a
  claim about the market.

### Reference figures

The optional slow test (`pytest --run-slow`) fetches the 2010-11 to 2025-26 seasons of
the four leagues and checks that the earlier analysis reproduces. On 2026-12-08 it gave:

| Rule (both teams ≥ 5 earlier matches) | GG rate | Wilson 95 % | Matches |
|---|---|---|---|
| Baseline (every eligible match) | 53.4 % | 52.7–54.1 % | 19,997 |
| Home team failed to score last match | 52.6 % | 51.3–53.8 % | 6,050 |
| Away team failed to score last match | 53.0 % | 51.6–54.5 % | 4,700 |
| Home team failed to score in 2+ in a row | 53.7 % | 51.2–56.1 % | 1,595 |
| Both teams failed to score last match | 51.7 % | 49.1–54.2 % | 1,479 |
| Both teams > 1.5 GF and > 0.5 GA per match | 59.8 % | 57.7–61.9 % | 2,116 |

The "after a blank" rules sit at or slightly below the baseline, with intervals that
overlap it: a blank tells you nothing useful about GG next time. The season-average
rule is the only one here whose interval clears the baseline.

## Consequences

- **No look-ahead by construction**, and a property test guards it.
- **Shared code.** Backtest features reuse `stats/team.py`, so a fix to the stats is
  automatically a fix to the backtest.
- **Cost.** `team_stats` is recomputed from each team's earlier matches for every match.
  Each call sees at most one team's season, so 16 seasons of four leagues take seconds.
  If it ever gets slow, an incremental version can be checked against this one.

### What the backtest can't tell you

- **The odds that were on offer.** football-data.co.uk has some closing odds, but not
  for GG, and the backtest uses none. A 59.8 % hit rate means break-even odds of about
  1.67; whether any bookmaker offered more than that on those matches, after its margin,
  is a separate question this code doesn't answer.
- **Whether you could have got on.** Stake limits, account restrictions and price moves
  are outside the data.
- **Multiple testing.** Try enough rules and some will beat the baseline by chance. The
  interval covers one rule tested once, not the best of many. A rule found by searching
  should be checked on seasons it wasn't chosen on.
- **The future.** Leagues change through promotion, rule changes such as VAR, and
  shifting styles of play. A rule that held from 2010 to 2026 may not hold next season,
  and the per-season breakdown is the place to look for drift.
- **Anything about one match.** A rule's hit rate describes a large group of past
  matches. It isn't a probability for any single upcoming game, and no team is ever
  "due".

---

*This is descriptive statistics, not betting advice. Past results, streaks and runs do
not tell you what will happen next. If you bet, only stake what you can afford to
lose. For help, visit [BeGambleAware](https://www.begambleaware.org/).*
