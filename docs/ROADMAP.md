# gg-tracker roadmap

A stage-by-stage plan for **gg-tracker**. It provides football GG/NG and goals analytics for the
Premier League, La Liga, Serie A and Bundesliga, through a Python stats engine, a
static React site, an MCP server and Claude Code agents.

Project context and working rules for Claude are in [../CLAUDE.md](../CLAUDE.md).

## Goals

- **Useful, honest stats.** Per-team and per-league GG/NG, goals and over 2.5
  figures, built from public data.
- **Honest about prediction.** Our backtest shows that "a team is due a goal after a
  blank" has no predictive value, while season averages do. The site and
  reports say so plainly.
- **Showcase modern tooling.** A typed Python package, a static web app, an MCP
  server, CI/CD and a scheduled AI agent that has guardrails and human approval.
- **Zero running cost.** Everything fits the owner's Claude Pro plan and the free
  GitHub tiers. No always-on backend.

> **Data credit:** match data comes from
> [football-data.co.uk](https://www.football-data.co.uk/), and upcoming fixtures from
> [football-data.org](https://www.football-data.org/), both used with thanks.
>
> **Responsible gambling:** gg-tracker shows descriptive statistics, not betting
> advice. Past results do not guarantee future outcomes. If you bet, only stake
> what you can afford to lose. For help, visit
> [BeGambleAware](https://www.begambleaware.org/) or a local support service.

---

## Stage 0: Setup and Claude Code config ✅

**Goal:** a clean monorepo skeleton and a well-configured Claude Code setup.

**Deliverables**
- [x] `CLAUDE.md` and `docs/ROADMAP.md`
- [x] `.claude/settings.json` with a project permission allowlist for safe read-only
      and test commands, and deny rules for force-push, `.env` and secrets
- [x] `.gitignore` for Python, Node, `.env` and data caches
- [x] uv workspace root (`pyproject.toml`)
- [x] pnpm workspace (`pnpm-workspace.yaml`), *moved to Stage 3; landed in step 3.1*
- [x] `docs/adr/0001-static-site-build-time-computation.md`
- [x] `docs/how-this-was-built.md` with its first dev-log entry
- [x] Branch protection on `main`: PRs required, squash merge only, status checks
      (ruleset `protect-main` requires the `python` check; squash-only is set in the
      repo settings)

**Done when:** the repo has its skeleton, `main` is protected, and Claude Code
loads the project context.

---

## Stage 1: gg-tracker-stats core and tests ✅

**Goal:** a typed, well-tested stats engine with a CLI.

**Deliverables**
- [x] `packages/gg-tracker-stats` package (src layout, import `gg_tracker_stats`) with Pydantic v2 models for matches,
      team stats and league overviews
- [x] `fetch`: download season CSVs per league using httpx, with timeouts, a
      local cache and polite rate-limiting. Validate rows at the boundary.
- [x] Per-team stats:
  - [x] Home and away goals for and against, per match and on average
  - [x] GG/NG flags per match, current GG/NG run, and the last-5 results
  - [x] Current scoring and conceding droughts (no-score and no-concede streaks).
        Longest droughts moved to [Later / ideas](#later--ideas)
- [x] League overviews:
  - [x] GG %, goals per match, over 2.5 %
  - [x] Longest and average GG and NG runs
  - [x] GG % by matchday (derived matchdays, see ADR-0003)
- [x] `build`: write versioned static JSON (`schema_version`) plus exported JSON Schema
  - [x] `export_site` writes `index.json` and `leagues/{code}.json`, and the schemas
        are generated into `schemas/` with golden-file, schema and drift tests (ADR-0005)
  - [x] `gg-tracker build` CLI command
- [x] `backtest`: compare the "due after a blank" heuristic against
      season-average baselines. Output a reproducible summary.
  - [x] Point-in-time rule backtest: hit rate, Wilson 95 % interval, baseline,
        break-even odds, by league and season (ADR-0004)
  - [x] `gg-tracker backtest` CLI command: text table or `--json` (the result carries
        its rule), with example rules in `docs/examples/`
  - Proper scoring and calibration moved to [Later / ideas](#later--ideas)
- [x] Typer CLI with `gg-tracker fetch | build | backtest` (plus `schemas`)
- [x] Tests: pytest unit tests on small fixture CSVs, plus Hypothesis
      property tests for invariants. mypy `--strict` and ruff clean.

**Done when:** `uv run pytest` passes, `gg-tracker build` writes the site JSON for all 4
leagues, and `gg-tracker backtest` prints the backtest summary (text, or `--json`).

---

## Stage 2: GitHub Actions data pipeline ✅

**Goal:** automated quality gates and data refresh.

**Deliverables**
- [x] `ci.yml`: runs on PRs and does ruff, mypy, pytest, with uv caching (web lint,
      tests and pnpm caching moved to Stage 3, with `apps/web`)
- [x] `update-data.yml` (step 2.1): Mon, Tue and Fri at 06:17 UTC and on manual dispatch
      (with a `dry_run` option). Fetch, build and validate against `schemas/`, then
      commit to the `data` branch only on real changes. Read-only build job;
      `contents: write` only on the publish job. Never touches `main`.
- [x] Decide where the JSON lives: an orphan `data` branch
      ([ADR-0006](adr/0006-data-branch.md)), not `main` or a release asset
- [x] Schema-drift guard (step 2.2): `scripts/schema_guard.py` in `ci.yml` fails a PR
      whose schema change is breaking without a `schema_version` bump
      (ADR-0005, amendment 1)
- [x] Failure visibility (step 2.2): a failed `update-data.yml` run opens one
      `data-pipeline` issue (or comments on the open one); the next successful run
      comments and closes it. `issues: write` only on the `report` job.

**Done when:** a scheduled run publishes validated JSON to the `data` branch (a commit
only when the data changed), and CI blocks bad PRs.

---

## Stage 3: React site on GitHub Pages ✅

**Goal:** a fast static site that presents the stats honestly.

**Deliverables**
- [x] `apps/web` (step 3.1): Vite, React, TypeScript (strict), Tailwind, Biome, Vitest
      and Testing Library; hash routing under `/gg-tracker/`
      ([ADR-0007](adr/0007-hash-routing.md)); a typed data loader that checks
      `schema_version`, with friendly error states; a placeholder leagues page
- [x] pnpm workspace (`pnpm-workspace.yaml`), moved here from Stage 0
- [x] TS types generated from the JSON Schema (`pnpm gen:types`), with a check that
      they are current (`pnpm check:types`, in CI and in the tests)
- [x] League overview (step 3.4): KPIs, a GG % by matchday chart (Recharts), and run
      stats. It sits above the team table on each league page rather than on a page
      of its own; incomplete matchdays are hatched, and the chart has a text summary
      and a "Show data" table.
- [x] Team pages: home/away tables (TanStack Table), GG/NG runs, last 5, droughts
  - [x] League team table (step 3.3): `#/league/:code` with league tabs, all/home/away
        GG/NG columns, runs, last 5, "in a row without…" counts and the last match;
        sortable, with the sort in the URL (`?sort=…&dir=…`)
  - [x] Team pages (step 3.5b): `#/league/:code/team/:slug`, linked from the team
        table, with all/home/away figures, current runs, "in a row" counts and the
        season's results newest first, from the new `matches/{code}.json` (ADR-0009)
- [x] "Does a blank mean a goal is due?" page that presents the backtest result plainly
      (step 3.5a): `#/findings`, "Is a goal ever due?", with team-level rates after
      streaks, the rule comparison, season by season, its limits and the
      responsible-gambling note
  - [x] `findings.json` for that page (planned as `backtest.json`): `gg-tracker build`
        writes it from every completed season when their CSVs are present. Team-level
        conditional rates with Wilson intervals, plus the baseline, season-averages and
        after-a-blank rules overall and per season. A new, additive contract file
        (`schema_version` 1); historical CSVs are cached in Actions (ADR-0008).
- [x] Footer crediting football-data.co.uk, plus the responsible-gambling note (live
      since step 3.1)
- [x] Vitest and Testing Library tests for key components (every page and the table,
      overview, charts and loader; step 3.6 adds title checks)
- [x] `pages.yml` (step 3.2): build `apps/web`, copy the `data` branch into
      `dist/data/`, deploy to https://psyrrasg.github.io/gg-tracker/, then smoke-check
      the live `data/index.json`. Runs on site changes pushed to `main` and on manual
      dispatch.
- [x] Call the Pages deploy from `update-data.yml` via `workflow_call` after a real
      data push (pushes made with `GITHUB_TOKEN` don't trigger workflows; ADR-0006,
      amendment 1). Moved here from Stage 2.
- [x] `ci.yml`: a `web` job (types current, Biome, tsc, Vitest, build) with pnpm
      caching (moved here from Stage 2)
- [x] Basic accessibility: keyboard navigation, chart alt text and summaries, contrast.
      Step 3.6: an axe WCAG 2.1 AA scan of every page in e2e, which found and fixed sort
      buttons whose names didn't contain their visible text (WCAG 2.5.3)
- [x] Polish (step 3.6):
  - [x] Playwright e2e tests (`pnpm e2e`, `ci.yml` job `e2e`) against `vite preview` of
        a production build, with the golden fixtures staged by `stage_site_data.py`
        ([ADR-0010](adr/0010-e2e-tests.md)); HTML report uploaded on failure
  - [x] Bundle budget (`pnpm --filter gg-tracker-web size`, in the `web` job): gzip
        sizes vs `apps/web/bundle-budget.json`, set at today's sizes + 10 %. Recharts
        is tree-shaken and only in lazy chunks
  - [x] Per-route document titles, meta description, Open Graph and Twitter card tags,
        a 1200×630 `og.png` rendered from `apps/web/assets/og-image.svg`, and a favicon
  - [x] README rewrite (live link, screenshot, finding, architecture diagram, stack,
        how it was built, local run, credit, responsible gambling, license)

**Done when:** the site is live on Pages and shows current data for all 4 leagues.

---

## Stage 4: MCP server and tool evals ✅

**Goal:** expose the gg-tracker stats to Claude and other MCP clients, safely.

**Deliverables**
- [x] `apps/mcp`: Python MCP server built on the official `mcp` SDK, using the stdio transport
      (step 4.1: `gg-tracker-mcp`, a uv workspace member, `mcp>=2.3,<3`;
      [ADR-0011](adr/0011-mcp-server-design.md))
- [x] Read-only tools (step 4.1): `list_leagues`, `league_overview`, `team_stats`,
      `screen_teams`, `gg_by_matchday`, `team_results`, `findings` (the provisional
      `gg_runs` / `compare_teams` / `backtest_summary` became these), plus resources
      `gg-tracker://leagues/{code}/overview` and `gg-tracker://findings`. Fuzzy team
      names with "did you mean", output caps, compact JSON with output schemas
- [x] Reads only our public JSON over HTTPS, with no other network access, no
      file writes and no shell. Inputs are validated with Pydantic. A local source only
      via `GG_TRACKER_DATA_URL` (localhost or files), never from tool arguments; 5-minute
      cache; friendly errors
- [x] Tolerant reader: producers strict, consumers ignore unknown fields
      (ADR-0005, amendment 2)
- [x] Tool descriptions follow the honesty principle: no "due" language (tested)
- [x] Registered in `.mcp.json` as `gg-tracker` for Claude Code (live data)
- [x] Tool evals (step 4.2): `evals/`, 10 scripted questions with expected tool calls and
      answers checked against values derived from the golden fixtures, run locally with
      `claude -p` (`uv run python evals/run.py`). Only the grading tests run in CI, since a
      run uses the owner's Claude plan. First run: 8/10 passed. After the fixes, both
      failed cases passed on a re-run (`evals/results/`)
- [x] Packaged for PyPI (step 4.3): `gg-tracker-stats` and `gg-tracker-mcp` 0.1.0 with
      READMEs, license, `py.typed`, URLs and `--version`. `release.yml` publishes on tags
      `gg-tracker-stats-v*` / `gg-tracker-mcp-v*` (TestPyPI by hand) with trusted
      publishing, an approval per environment, attestations and a smoke test. CI builds
      and checks both packages on PRs ([ADR-0012](adr/0012-release-process.md),
      [RELEASING.md](RELEASING.md))
- [x] First release published (2026-12-10): TestPyPI rehearsal, then PyPI, stats first:
      [gg-tracker-stats 0.1.0](https://pypi.org/project/gg-tracker-stats/0.1.0/) and
      [gg-tracker-mcp 0.1.0](https://pypi.org/project/gg-tracker-mcp/0.1.0/)
- [x] README section on install and config for Claude Desktop and Claude Code

**Done when:** `uvx gg-tracker-mcp` (or similar) works in Claude, and the evals pass.

---

## Stage 5: Weekly report agent ✅

**Goal:** a scheduled AI-written weekly round-up that stays grounded and gets human review.

**Deliverables**
- [x] **Facts** (step 5.1): `scripts/weekly_facts.py` compares the latest `data`-branch
      snapshot with the one from about a week earlier and writes `facts.json` per league:
      new results, runs started/extended, droughts, GG % and goals-per-match changes,
      matchday completeness. Golden tests on two fixture snapshots
      ([ADR-0013](adr/0013-weekly-report-agent.md))
- [x] **Skill:** `.claude/skills/weekly-report/SKILL.md`, a one-line headline plus one
      short section per league, descriptive only, findings link when runs come up, and
      the responsible-gambling line
- [x] **Grounding check:** `scripts/report_grounding.py` matches every number to
      facts.json or the recorded tool outputs (rounding tolerance), bold team names and
      headings to the data, and links to an allowlist; rejects predictive wording. The
      job fails and lists anything unmatched
- [x] `weekly-report.yml`: Tuesday 07:43 UTC plus `workflow_dispatch` (`dry_run`,
      `model`). The AI job (`write`) has `contents: read` only, the owner's subscription
      token, no Bash or web, the gg-tracker MCP tools on the local data checkout, a turn
      cap and timeouts. A separate job without AI (`propose`) runs the check and opens
      the PR
- [x] **Cost and usage logging:** turns, tokens, duration and tool calls in the job
      summary (`scripts/agent_run.py`), which also fails the job if a tool outside the
      allowlist ran
- [x] **Human approval:** the report arrives as a PR (`reports/<year>-W<week>.md`) and is
      published only on merge; failures open or update one `weekly-report` issue
- [x] Web: `#/reports` lists the reports and `#/reports/<year>-W<week>` shows one, rendered
      with react-markdown (no raw HTML, allowlisted elements, http(s) links only). Reports
      are bundled at build time; a merged report redeploys the site
- [x] First report PR from a real run (2026-12-11): three dry runs, then run 48684379889
      opened #33; merged and live at `#/reports/2026-W50`
- [x] Interactive `@claude` triggers, limited to the repo owner (step 5.2): `claude.yml`,
      gated to PsyrrasG on this repository (never forks), the job's own token, allowlisted
      tools; tested on sample events ([ADR-0014](adr/0014-claude-pr-assistant.md))

**Done when:** a weekly run opens a grounded report PR within Pro-plan limits.

---

## Stage 6: Optional hosted MCP server

**Goal:** an optional remote deployment of the MCP server.

**Deliverables**
- [ ] Dockerfile (slim, non-root user) and a streamable HTTP transport option
- [ ] Image published to GHCR from a tag
- [ ] Threat model and notes covering rate limits, no secrets, and read-only behaviour
- [ ] Hosting only if it stays free. Otherwise ship the image and document self-hosting.

**Done when:** the image runs locally with `docker run` and passes the same evals.

---

## Stage 7: Polish ✅

**Goal:** make the project presentable as a portfolio piece.

**Deliverables**
- [x] README: overview, screenshots, architecture diagram, quick start,
      data credit, honesty and backtest summary, responsible-gambling note (done early,
      in step 3.6; rewritten as a landing page in Stage 7 with badges, fresh screenshots
      from a production preview, the weekly report and the MCP server)
- [x] `SECURITY.md`: secrets handling, least-privilege workflows, how to report issues
      (reviewed as a whole in Stage 7)
- [x] Final pass on the dev log and the ADRs (links, statuses and outdated notes only)
- [x] Repository description, homepage and topics; GitHub Releases for the 0.1.0 tags

**Pending (manual):** the first live test of the `@claude` assistant (ADR-0014), as
described in its PR: a throwaway issue, a comment without `@claude`, then a small task
on a test PR.

**Done when:** a newcomer can understand, run and trust the project from the README.

---

## Stage 8: Upcoming fixtures

**Goal:** show the coming round's fixtures next to both teams' season figures, as
descriptive context only: no predictions, no "due" framing.

**Deliverables**
- [x] **8.1 Fixtures data:** `gg-tracker fixtures` writes `fixtures.json` (schema
      version 1, a new additive file) for the current weekend or midweek window, in
      Europe/London time. Fixtures come from football-data.org's free API, through a
      small provider interface and a competitions config. Teams are mapped by provider id
      to our names and slugs. The command runs polite HTTP, needs a token from the
      environment, and fails loudly on unmapped teams or unknown statuses
      ([ADR-0015](adr/0015-upcoming-fixtures.md))
- [x] **8.2 Fixtures page:** `#/fixtures/:code` reads `fixtures.json` and joins each team
      with `leagues/{code}.json` by slug (a missing team shows "–"). Fixtures are grouped
      by local date, in the visitor's time zone, and hidden 3 h after kick-off. From
      1280 px a mirrored table puts the home team's overall and home figures left of the
      fixture and the away team's away and overall figures right of it, newest Last 5
      result nearest the centre; below that, a card per fixture. Postponed and
      provisional times are labelled, an unpublished file or an empty window gets a
      friendly note, and the footer credits football-data.org
- [x] **8.3 Pipeline:** `update-fixtures.yml` (Tue and Fri 07:47 UTC) builds
      `fixtures.json` with the token as an Actions secret in one step, validates it and
      publishes only that file to the `data` branch on a real change; the site stages it.
      Results (`update-data.yml`) moved to Tue and Fri 06:17 UTC, after each window,
      with a completeness check against the ended window's fixtures. Shared concurrency
      group, separate failure issues ([ADR-0006](adr/0006-data-branch.md) amendment 2,
      [ADR-0015](adr/0015-upcoming-fixtures.md) amendment 1)
- [x] **8.4 Site polish** (web only, three review rounds):
      - **Icons and colours:** inline SVG flag icons for the leagues; NG chips in soft
        rose.
      - **Last 5 order:** each Last 5 header says its direction ("New ← Old",
        "Old → New").
      - **Tables:** column and header lines in every table.
      - **League tables:** "Overall", "Home" and "Away" groups, each ending with a small
        "without" above "Scoring" and "Conceding".
      - **Title Case** in every label, heading, tab, nav item and page title.
      - **Fixtures:**
        - the table is centred, larger and one line per row, without date rows or Pos,
          with "Matches";
        - the kick-off time is in a tooltip (hover, focus, tap) and in the row's
          accessible name;
        - from 1280 px the table scrolls sideways inside its own box.
      - **Header:** a sticky header with underline tabs, `aria-current`, and hover and
        focus styles. It follows the system's dark mode; the pages stay light. Phones get
        a sideways-scrolling tab strip.
      - **Screenshots:** the README images were refreshed.
- [x] **8.6 Points and results:** `leagues/{code}.json` gains wins, draws, losses, points and
      goal difference for each team's all, home and away figures (additive; `schema_version`
      stays 1). The league tables get a P column and three header rows (group, then Results and
      Goals, then column), and sort by points by default, then goal difference, goals for and
      name. All groups scroll sideways in their own box; a switch (`?view=`) shows only
      Overall, Home or Away, which fits 1280 px. The README's table images were refreshed
      from the live data
- [x] **8.7 Web polish:** the matchday chart's bars are blue (`sky-600`, 4:1 on white), with
      the same hatching for incomplete matchdays. In the wide fixtures table the team names are
      smaller and not underlined, and every "vs" sits on one centreline; a long name is
      truncated and shown in full in the tooltip
- [x] **8.8 Navigation and reports:** the header reads League Tables, Fixtures, Weekly
      Reports, Findings (URLs unchanged), with matching page titles. A weekly report shows
      each league in its own card with its flag, two to a row on wide screens, and the
      responsible-gambling note below them. The reports' Markdown didn't change

**Done when:** the live site shows the current window's fixtures, refreshed by the
pipeline, with both teams' figures and honest framing.

---

## Later / ideas

Not planned for now. Kept here so they aren't lost; pick one up by moving it into a stage.

- **Demo GIF or short video** of the site and the MCP server in Claude (moved from
  Stage 7 on 2026-12-11; the README has screenshots instead).

- **Longest scoring and conceding droughts** per team in a season (moved from Stage 1
  on 2026-12-09). The current streaks are done; this would add the season's longest.
- **Proper scoring and calibration for the backtest** (moved from Stage 1 on
  2026-12-09): Brier score or log loss and calibration of probability forecasts,
  comparing "due after a blank" with season averages as probabilities rather than
  selection rules.
- **Probability predictions for upcoming fixtures** (added 2026-12-11; the fixtures
  themselves moved into Stage 8 on 2026-12-19): a GG probability from season averages
  for each fixture, published only with honest evaluation: calibration plots and Brier scores on past seasons, compared with a
  base-rate forecast. A different product from today's descriptive pages; it would need
  its own honesty review and responsible-gambling framing.

## Non-goals

- No always-on backend, database or paid hosting.
- No betting tips, odds recommendations or "due a goal" predictions.
- No scraping: data comes only from football-data.co.uk's published CSVs and
  football-data.org's documented API (Stage 8).

## Open questions

- How many past seasons to include, balancing history depth against JSON size.
- The exact MCP tool set and naming, finalized in Stage 4.
- Whether the hosted MCP server (Stage 6) is worth doing at all.
