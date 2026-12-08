# Example backtest rules

Rules for `gg-tracker backtest --rule FILE`. Each file is a JSON `Rule` (see
`gg_tracker_stats.backtest` and [ADR-0004](../adr/0004-backtest-methodology.md)).

| File | Selects matches where… |
|------|------------------------|
| `rule-season-averages.json` | both teams have scored **more than** 1.5 and conceded **more than** 0.5 goals per match so far this season |
| `rule-after-a-blank.json` | the home team failed to score in its previous match |

Averages and streaks only use matches played **before** each match, and both teams need
at least `min_matches_played` earlier matches.

```sh
uv run gg-tracker fetch --seasons 1011-2526
uv run gg-tracker backtest --rule docs/examples/rule-season-averages.json
```

On 2010-11 to 2025-26 (all four leagues), the season-averages rule hit GG in 59.8 % of
2,116 matches, against a 53.4 % baseline. The after-a-blank rule hit 52.6 % of 6,050,
in line with the baseline: a blank says nothing about the next match.

---

*Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. This is descriptive statistics, not betting advice: past hit rates are not
predictions. If you bet, only stake what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).*
