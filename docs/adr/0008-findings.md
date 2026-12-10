# ADR-0008: findings.json and the historical CSV cache

- **Status:** Accepted
- **Date:** 2026-12-10

> Related: [ADR-0004](0004-backtest-methodology.md) (backtest method),
> [ADR-0005](0005-json-data-contract.md) (data contract),
> [ADR-0006](0006-data-branch.md) (data branch).

## Context

The honesty principle rests on one backtest result: "a team is due a goal after a
blank" predicts nothing, while season averages carry some signal. Until now that result
lived only in ADR-0004 and the `backtest` CLI, so the site couldn't show it. The site has
no backend, so the result has to be published as static JSON, and it needs the CSVs of
every completed season since 2010-11 (64 files), not just the current one.

## Decision

**A new contract file, `findings.json`,** next to `index.json` on the `data` branch.
It is defined by the Pydantic `FindingsFile` export model (`findings.schema.json`) and
starts at `schema_version` 1, the same version as the other files. It is a new file, so
nothing existing breaks. It holds:

- `team_rates`: three tables of conditional rates, each with n, hits, a rate and a
  Wilson 95 % interval, overall and per bucket:
  - score next, after 0 / 1 / 2+ blanks, for teams averaging more than 1.5 goals
    scored;
  - concede next, after 0 / 1 / 2+ clean sheets, for teams averaging more than 0.5
    conceded;
  - next match GG, after an NG run of 0 / 1 / 2 / 3 / 4+.
- `rules`: `run_backtest` results for the baseline, season-averages and after-a-blank
  rules, overall and per season. The rules are package constants (`rules.py`), and a
  test keeps them equal to `docs/examples/rule-*.json`.
- `method`: the minimum matches played (5) and plain-language notes on point-in-time
  evaluation and independence.

**The same point-in-time rules as the backtest (ADR-0004).** Each league-season starts
empty and is walked in date order, and each match is judged before it joins the
history. An observation is one team in one match, and it counts only when both teams
have at least 5 earlier matches, which is the backtest's eligible set.

**Caveat, stated on the page:** in the GG table every match counts once per team, and
the two observations share one result. Matches within a season aren't independent
either. So the intervals are somewhat too narrow. This doesn't change the conclusion,
which rests on large overlaps.

**The page's wording is derived from the data.** The takeaways, the short answer and
the chart summaries are computed from `findings.json`, using interval overlap against
the "0" bucket or the baseline. A future season can change the copy, but the copy can't
contradict the numbers. A gap that is the opposite of "due" (fewer goals conceded after
clean sheets) is described as such, never as a betting signal.

**Building it.**
- `gg-tracker build` writes `findings.json` when every CSV from 2010-11 to the last
  completed season is in `data/raw/`. Otherwise it notes what's missing and the fetch
  command to run.
- `--require-findings` turns a missing CSV into a failure. The pipeline uses it, so a
  lost cache fails loudly instead of quietly dropping the file.
- `publish_data.py` validates the file against its schema and ignores its
  `generated_at` when deciding whether anything changed. It refuses to remove a
  published `findings.json`.

**Caching the historical CSVs.** Completed seasons don't change.
- `update-data.yml` restores them with `actions/cache`. The key is
  `football-data-<range>-v1` (for example `football-data-1011-2526-v1`), with
  `restore-keys: football-data-`, so when a season ends the previous cache is restored
  and only 4 files are added.
- `gg-tracker completed-seasons` gives the range.
- `gg-tracker fetch --missing-only` downloads only absent files, so a warm cache makes no
  requests to football-data.co.uk.
- Cached CSVs pass through the same Pydantic validation as fresh ones. A corrupt cache
  fails the build; bumping `-v1` discards it.

## Consequences

- The site can show the finding with real numbers. The MCP server can serve the same
  file later.
- Scheduled runs are polite: after the first warm-up, completed seasons cost no
  requests.
- `findings.json` changes only when a season completes or the method changes, so it
  rarely adds to data-branch commits.
- The cache is a convenience, not a source of truth. If it expires (7 days unused),
  the next run downloads the 64 files again, once.
- The engine takes about 20 s over 16 seasons, which is acceptable in the scheduled job.
