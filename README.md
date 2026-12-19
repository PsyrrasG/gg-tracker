# gg-tracker data

This is the `data` branch of [gg-tracker](https://github.com/PsyrrasG/gg-tracker).
It holds only the generated site JSON and has no code. Two scheduled workflows on
`main` write it, so don't edit it by hand: `update-data.yml` (results, Tuesday and
Friday mornings) and `update-fixtures.yml` (fixtures, Tuesday and Friday mornings).
Each commit here is a real data update (see ADR-0006 on `main`).

- `index.json`: season, generation time, source credit, and one entry per league
- `leagues/{E0,SP1,I1,D1}.json`: per-league overview, GG % by matchday and team stats
  (each team with its URL slug)
- `matches/{E0,SP1,I1,D1}.json`: every played match of the season, oldest first, with
  matchday, both teams' slugs and the full-time score (ADR-0009)
- `findings.json`: does a streak make a goal "due"? Team-level rates and rule
  comparisons over every completed season since 2010-11 (ADR-0008)
- `fixtures.json`: the current weekend (Fri–Mon) or midweek (Tue–Thu) window's
  upcoming fixtures, in London time, with postponed matches marked; no statistics
  (ADR-0015). The free API it comes from publishes schedules with a delay, so check the
  official league site before relying on a kick-off time.

The format is defined by the JSON Schemas in `schemas/` on `main`, and versioned by
`schema_version` (ADR-0005). Raw CSVs are never committed.

Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), and
upcoming fixtures from [football-data.org](https://www.football-data.org/), both used
with thanks.

**Responsible gambling:** this is descriptive statistics, not betting advice. Runs and
droughts do not tell you what will happen next, including in the listed fixtures. If you bet, only stake what you can
afford to lose. For help, visit [BeGambleAware](https://www.begambleaware.org/).
