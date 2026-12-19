# ADR-0015: Upcoming fixtures from football-data.org

- **Status:** Accepted
- **Date:** 2026-12-19

> Related: [ADR-0001](0001-static-site-build-time-computation.md) (static site, build-time
> computation), [ADR-0005](0005-json-data-contract.md) (data contract),
> [ADR-0006](0006-data-branch.md) (data branch), [ADR-0008](0008-findings.md) (a new
> additive file), [ADR-0009](0009-matches-and-team-slugs.md) (team slugs). Code:
> `packages/gg-tracker-stats/src/gg_tracker_stats/fixtures/`.

## Context

Stage 8 adds a Fixtures page: the coming round's matches, each joined with the two
teams' season figures. football-data.co.uk's CSVs hold only matches that have been
played, so upcoming fixtures need a second source. That source must:

- be free and allow automated use within its limits (the project has no paid APIs);
- cover the Premier League, La Liga, Serie A and Bundesliga, and a cup later;
- give kick-off times in a fixed time zone, plus a status that marks postponements;
- be read at build time like everything else: no backend, no live calls from the site.

This step covers the data only: a `gg-tracker fixtures` command and a `fixtures.json`
contract. The page and the pipeline come in later steps.

## Decision

### Source: football-data.org v4, free tier

[football-data.org](https://www.football-data.org/) has a documented REST API
(docs.football-data.org, v4). Its free tier covers 12 competitions, including the four
leagues (codes `PL`, `PD`, `SA`, `BL1`) and the Champions League (`CL`). We use one
endpoint: `GET /v4/competitions/{code}/matches?dateFrom=…&dateTo=…`, one request per
competition per run.

- **The token** is read from the `FOOTBALL_DATA_ORG_TOKEN` environment variable and sent
  only in the `X-Auth-Token` header. It never goes into a URL, a message, a log or a
  file. It is wrapped in `ApiToken`, whose repr is masked, and the CLI turns off local
  variables in tracebacks. A missing token stops the command before any request. In CI
  it will be a GitHub Actions secret.
- **Limits:** the free tier allows 10 requests a minute and answers 429 above that,
  with `X-RequestCounter-Reset` giving the seconds left. We keep at least 7 s between
  requests (at most about 8.6 a minute, retries included), wait out a 429 (capped at
  65 s), back off on 5xx and network errors, set a timeout and our User-Agent, and
  never follow redirects. These are the same rules as `fetch.py`. A run makes 4
  requests.
- **Delays:** the free tier says "Schedules delayed" and "Scores delayed", without
  saying by how much. A late change to a kick-off time may therefore show up late.
  `fixtures.json` says so in `source.freshness`, and the page should repeat it.
- **`dateTo`:** the docs disagree on whether it is inclusive. We ask for one extra day
  on each side of the window and keep only fixtures whose `utcDate` falls inside it, so
  the answer doesn't matter.
- **Attribution:** the documentation, coverage and pricing pages contain no attribution
  requirement (checked 2026-12-19; the terms URL returned 404). We credit
  football-data.org anyway, as we credit football-data.co.uk: in `source.credit`, the
  READMEs and this ADR.

### A small provider interface

`FixtureProvider` (`provider.py`) has a `name` and
`fetch(competition, window) -> list[ProviderFixture]`. A `ProviderFixture` is
provider-neutral: the provider's team ids and names, the kick-off in UTC, *our* status,
`time_confirmed` and the matchday. A provider drops matches that won't be played or have
started, and raises `ProviderError` on anything it doesn't understand: an unknown status,
a missing field or an unexpected HTTP answer. Everything after that is the same for every
provider (`build.py`): clipping to the window and to `now`, mapping teams, and sorting.

`competitions.json` maps our code to `{name, kind: league | cup, provider,
provider_code}`. Adding the Champions League, or moving a league to another provider,
means a config entry, the provider's team mapping, and (for a new provider) one module.
The rest stays the same.

### Windows, in Europe/London time

- **weekend:** Friday 00:00 to Monday 23:59; **midweek:** Tuesday 00:00 to Thursday
  23:59. In code they are half-open intervals, `[Fri 00:00, Tue 00:00)` and
  `[Tue 00:00, Fri 00:00)`, so together they tile the week with no gap at 23:59:59.x.
- With no option, a run uses the window that contains `now`. `--window K` gives that
  kind's current window, or else the next one: `--window weekend` on a Tuesday gives the
  coming weekend. `--now` replaces the clock, for tests and reruns, and must carry a time
  zone.
- Fixtures that kick off at or before `now` are dropped, so a Saturday run shows only
  what is still to come.
- `fixtures.json` records the window as UTC instants, plus `timezone: "Europe/London"`.

**Why London:** the site's existing times are UK times (football-data.co.uk gives
kick-offs in UK time), and the audience reads the rounds that way. In all four leagues,
weekend rounds run from Friday to Monday and midweek rounds from Tuesday to Thursday.
Continental time is only an hour ahead: a Monday 21:00 kick-off in Madrid is 20:00 in
London, still inside the weekend. Window boundaries
are London midnights, so they move with UK summer time: 00:00Z in winter, 23:00Z the day
before in summer. The windows around the clock changes are an hour shorter or longer.
Python's `zoneinfo` does this, with `tzdata` as a runtime dependency so the zone also
resolves on systems without a time zone database (Windows, slim containers). Property
tests check the tiling, the boundaries and the clock changes from 2020 to 2040.

### Statuses

| Provider status | In `fixtures.json` |
|---|---|
| `TIMED` (exact time set) | `scheduled`, `time_confirmed: true` |
| `SCHEDULED` (rough date only) | `scheduled`, `time_confirmed: false` |
| `POSTPONED` | `postponed`, at its original date, so the page can say so rather than drop it |
| `CANCELLED`, `AWARDED` | dropped: no match will be played |
| `IN_PLAY`, `PAUSED`, `EXTRA_TIME`, `PENALTY_SHOOTOUT`, `SUSPENDED`, `FINISHED` | dropped: already kicked off |
| anything else | the command fails, naming the status |

Our status enum belongs to us, so a second provider maps onto the same two values.

### Team names: a committed mapping, keyed by provider id

`fixtures/team_maps/football-data.org.json` maps each provider team id to
`{league, provider_name, name, slug}`. `name` is football-data.co.uk's name, and `slug`
is the slug the site already uses (ADR-0009). A team's identity across competitions is
`(league, slug)`, its own league being the one whose file has its stats. This lets a
cup fixture between an English and a Spanish club join both teams' figures. We use ids
rather than names because the provider can rename a club ("Nottingham Forest FC") while
its id stays the same. `provider_name` is kept only for review.

The mapping was built from the provider's team lists for 2026-27 (78 teams), which the
owner fetched with their own token, outside the repository. A test checks that every
team in the golden fixture season is mapped with the same name and slug.

An unmapped team, usually a newly promoted one, **fails the command**, with one message
listing every unknown id and name in every competition. It is never dropped or guessed.
In a league, a team mapped to a different league also fails, which catches a mapping
left over from last season. The fix is a small PR to the mapping.

### `fixtures.json`, a new additive file

`FixturesFile` in `export.py` (`fixtures.schema.json`, `schema_version` 1) holds:

- `generated_at`: the `now` the run used;
- `source`: the football-data.org name, URL, credit, freshness note and the
  responsible-gambling note;
- `window`: kind, start, end (excluded) in UTC, and the time zone;
- `competitions`: in config order, each with code, name, kind and `fixtures`. Every
  competition is listed, even with no fixtures. Each fixture has its kick-off in UTC,
  status, `time_confirmed`, matchday (or null) and both teams as `{league, slug, name}`.

The list is called `competitions` rather than `leagues` so a cup fits without a rename.
There are no stats in the file: the site joins with `leagues/{code}.json` by slug.
Output is deterministic, like every other file (ADR-0005): fixtures are sorted by
kick-off, then home slug, then away slug. A golden-file test runs the command end to end
over synthetic API responses. No real API data is committed, and tests make no network
calls.

The file is new, so the schema guard allows it without a version bump. `publish_data.py`
looks only for the files it knows, so a `fixtures.json` in `site-data/` is ignored until
the pipeline step adds it on purpose.

## Consequences

- **Fixtures are build-time data**, like everything else. The site never calls the API,
  and the token never leaves the build environment.
- **A second source, a second credit.** football-data.org joins football-data.co.uk in
  the READMEs and in the file's `source`.
- **The package ships two JSON files.** `competitions.json` and the team mapping are
  package data that the code reads at runtime. `scripts/check_dist.py` bans `.json` in
  the wheel and the sdist, so the stats package lists these two by exact path in
  `package_data`. Any other JSON still fails the check, and a test keeps the list equal
  to the JSON files in `src/`. A new provider's mapping must be added there too.
- **Promotions need a mapping PR each summer.** The command fails loudly until it is
  merged. That is deliberate: a guessed match could attach the wrong team's figures to
  a fixture.
- **Free-tier delays are visible**, not hidden: `source.freshness` says kick-off times can
  lag.
- **Postponed matches stay listed** at their original date with `status: postponed`.
  The page has to show that status.
- **Cups need one more decision.** A cup brings teams from outside our four leagues, and
  knockout fixtures can have teams still to be decided. Both would fail today. Adding the
  Champions League means deciding how to show teams we have no stats for.
- **The windows encode a UK view of the week.** If the site ever serves another audience,
  the time zone is one constant (`windows.TIMEZONE`), but changing it changes the
  contract's meaning, so it would be a schema decision.


## Amendment 1 (2026-12-19): the fixtures pipeline

Step 8.3 publishes `fixtures.json` from a scheduled workflow (details of the data branch
side are in ADR-0006, amendment 2).

- **`update-fixtures.yml`** runs Tuesday and Friday at 07:47 UTC, and on manual dispatch
  (`dry_run`, `simulate_failure`). It is a second workflow, not a second schedule in
  `update-data.yml`. That gives each its own failure issue, keeps a results failure from
  blocking the next window's fixtures (and the reverse), keeps the token out of the
  results workflow, and avoids `if:` conditions on every job.
- **Which window:** `gg-tracker fixtures` with no `--window`, so the window containing
  the run. At 07:47 on Tuesday that is the midweek window just started; on Friday, the
  weekend window. No match in it has kicked off yet.
- **The token** is the repository secret `FOOTBALL_DATA_ORG_TOKEN`, given through `env`
  to the one step that runs `gg-tracker fixtures`. It is not set on the workflow or the
  job, and the publish job never sees it. A test pins this. Without the secret, the step
  fails with "missing token" and the `fixtures-pipeline` issue opens.
- **Publishing:** the build job (read-only) validates the file against
  `fixtures.schema.json` (`publish_data.py validate-fixtures`). The publish job
  (`contents: write`, stdlib only) copies only `fixtures.json` and the README, and only
  on a real change. Then `pages.yml` redeploys through `workflow_call`.
- **Staging:** `stage_site_data.py` copies the file into the site, so e2e now uses the
  real staging path instead of copying the golden file in by hand.
- **The snapshot ages.** The file is fetched when a window opens. A kick-off moved or a
  match postponed later in the window isn't reflected until the next run, on top of the
  free tier's own delay. The page already says times can lag. A postponement after the
  snapshot also trips the results completeness check, which has a manual override.
- **Republishing a window from its start** (added 2026-12-20, for the first publish,
  mid-weekend): a manual dispatch may pass `-f now=2026-12-18T00:00:00Z`, which reaches
  the fetch step through `env` and becomes `--now`. A first step checks it is empty or
  `YYYY-MM-DDTHH:MM:SSZ` and fails at once otherwise, before anything is installed (as
  `weekly-report.yml` checks `model`). Scheduled runs pass nothing. To make
  that useful, matches are no longer dropped by the provider's *current* status:
  started ones (in play, finished and so on) are kept as scheduled, and `build` drops
  everything that kicked off at or before `now`. With the real clock this drops exactly
  what was dropped before. Cancelled, awarded and suspended matches are still dropped,
  so the completeness check doesn't wait for a result they won't have. `generated_at`
  is always the real time of the run, not `--now`.

---

*Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), and
upcoming fixtures from [football-data.org](https://www.football-data.org/), both used
with thanks. This is descriptive statistics, not betting advice. Upcoming fixtures are
listed for information; past results, streaks and runs do not tell you what will happen
in them. If you bet, only stake what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).*
