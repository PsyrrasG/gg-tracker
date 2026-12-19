# CLAUDE.md — gg-tracker

Always-loaded project context. Keep it short; the full stage plan lives in
[docs/ROADMAP.md](docs/ROADMAP.md).

## What this is

**gg-tracker** is a football analytics portfolio project for the top 4 leagues:
Premier League, La Liga, Serie A and Bundesliga.

- **Per team:** home/away goals for and against per match, GG/NG runs
  (GG = both teams score, NG = not), last-5 results, and scoring/conceding droughts.
- **Per league:** GG %, goals per match, over 2.5 %, longest and average GG/NG runs,
  and GG % by matchday.
- **Data:** free CSVs from [football-data.co.uk](https://www.football-data.co.uk/).
  Always credit them on the site, in the README and in the MCP server's docs.
- **Fixtures (Stage 8):** upcoming fixtures from [football-data.org](https://www.football-data.org/)'s
  free API (ADR-0015); token only in `FOOTBALL_DATA_ORG_TOKEN`, never logged or in a URL.
  Credit it wherever fixtures appear.

## Honesty principle (non-negotiable)

- Our backtest showed that **"a team is due a goal after a blank" predicts nothing**,
  while **season averages do** carry signal. Present this plainly.
- Never describe droughts, streaks or runs as predictive, and never write
  copy, tool descriptions or reports that suggest a team is "due".
- Every user-facing doc or page includes a short **responsible-gambling note**: this
  is descriptive statistics, not betting advice. Gamble only what you can afford to
  lose, and link to support such as BeGambleAware.

## Repo layout (monorepo)

```
packages/gg-tracker-stats/   Python stats engine (import gg_tracker_stats) + Typer CLI
                      `gg-tracker` (fetch / build / backtest / fixtures); fixtures/ holds
                      the provider code, competitions.json and team_maps/ (ADR-0015)
apps/web/             React + TS + Vite static site (GitHub Pages, hash routing, ADR-0007),
                      reads static JSON; dev serves the golden fixtures at /gg-tracker/data/
                      (fixtures.json from tests/fixtures/expected_fixtures/, Dec 2026)
apps/mcp/             Python MCP server `gg-tracker-mcp` (uv workspace member, `mcp` SDK v2
                      MCPServer, stdio, ADR-0011): read-only tools over our public JSON,
                      tolerant reader (ignores unknown fields); published to PyPI later
evals/                MCP tool evals: cases.yaml, derive.py (expected values from the golden
                      fixtures), grading.py, run.py (`claude -p`), results/<date>.md
scripts/              Standalone tools for workflows: publish_data.py (validate the
                      JSON, sync the data branch), schema_guard.py (breaking-change
                      check), pipeline_issue.py (failure issue), stage_site_data.py
                      (copy data into the site build), check_dist.py and
                      smoke_release.py (release checks, ADR-0012), weekly_facts.py,
                      report_grounding.py and agent_run.py (weekly report, ADR-0013);
                      tests in scripts/tests/
.claude/skills/       weekly-report/SKILL.md: format and rules of the weekly report
reports/              Merged weekly reports, <year>-W<week>.md (added by report PRs)
.github/workflows/    CI on PRs, scheduled data updates (update-data.yml for results,
                      update-fixtures.yml for fixtures), Pages deploy,
                      release.yml (PyPI), weekly-report.yml (Claude Code Action, ADR-0013),
                      claude.yml (@claude assistant, owner only, ADR-0014)
docs/ROADMAP.md       Stage-by-stage plan
docs/adr/             Architecture Decision Records (NNNN-title.md)
docs/how-this-was-built.md   Dev log
```

There is **no always-on backend**. Data flows like this: CSV, then `gg-tracker build`,
then static JSON, which the web app and the MCP server read. A hosted MCP server
in Docker is an optional later stage.

**Where the data lives (ADR-0006):** the published JSON is on the orphan **`data`
branch** (`index.json`, `leagues/*.json`, `matches/*.json`, `findings.json`,
`fixtures.json`, `README.md`; no code), never
on `main`. `findings.json` (ADR-0008) is built from every completed season since
2010-11; the workflow keeps those CSVs in `actions/cache`.
Two workflows write it, sharing the `data-branch` concurrency group, and each commits
only when its data really changed (ADR-0006 amendment 2):
- `update-data.yml` (results) runs Tue and Fri at 06:17 UTC, after each window
  (Fri–Mon, Tue–Thu) closes. Before publishing it checks that every fixture of the ended
  window (the `fixtures.json` on `data`) has a result
  (`scripts/check_results_complete.py`); if not, it publishes nothing and fails with the
  list. Rerun later, or by hand with `-f skip_completeness=true` for a match postponed
  after the fixtures were published.
- `update-fixtures.yml` runs Tue and Fri at 07:47 UTC and publishes the starting
  window's `fixtures.json` (ADR-0015). It needs the repository secret
  `FOOTBALL_DATA_ORG_TOKEN`, used by one step only.

Raw CSVs (`data/raw/`) and local builds (`site-data/`) are gitignored. Run either by
hand with `gh workflow run <file>` (add `-f dry_run=true` to build and commit without
pushing), then `gh run watch`. A failed run opens one issue, labelled `data-pipeline` or
`fixtures-pipeline`, and that workflow's next successful run closes it. To test that
without touching the data, pass `-f simulate_failure=true`.

**The live site** is https://psyrrasg.github.io/gg-tracker/, deployed by `pages.yml`. It
reads `/gg-tracker/data/`, which is copied from the `data` branch at deploy time; in
development the same path serves the golden fixtures. Deploys run on site changes
pushed to `main` and after each real data push (`update-data.yml` or
`update-fixtures.yml` → `workflow_call`).
To redeploy by hand: `gh workflow run pages.yml`, then `gh run watch`. The deploy
smoke-checks the live `data/index.json`.

## Stack

**Python** (`packages/gg-tracker-stats`, `apps/mcp`)
- uv for environments, dependencies and the lockfile. Python 3.13.
- ruff for lint and format, mypy `--strict`.
- pytest + Hypothesis.
- Pydantic v2 models, httpx for HTTP.

**JavaScript** (`apps/web`)
- pnpm (workspace at the root, `apps/*`), Node from `.node-version`, Vite, React,
  React Router (hash routing), TypeScript (strict).
- TanStack Table, Recharts, Tailwind (v4, `@tailwindcss/vite`).
- Biome for lint and format. Vitest + Testing Library (jsdom).
- json-schema-to-typescript generates `src/types/generated.ts` from `schemas/`.

**Contract:** the Pydantic models are the single source of truth for the JSON
output. JSON Schema is exported from them, and TS types are generated from that
schema. Never hand-edit the generated types.

## Commands

Run from the repo root.

| Task                 | Command                         |
|----------------------|---------------------------------|
| Install Python deps  | `uv sync`                       |
| Lint                 | `uv run ruff check .`           |
| Format (CI: check)   | `uv run ruff format .` (CI: `uv run ruff format --check .`) |
| Type-check (strict via config) | `uv run mypy packages apps/mcp scripts evals` |
| Python tests         | `uv run pytest`                 |
| Tests with coverage  | `uv run pytest --cov=gg_tracker_stats` |
| Slow real-data tests | `uv run pytest --run-slow` (downloads 64 CSVs; never in CI) |
| Fetch CSVs           | `uv run gg-tracker fetch [--seasons 2627 \| 1011-2526] [--league E0 ...] [--missing-only]` (caches in `data/raw/`) |
| Completed seasons    | `uv run gg-tracker completed-seasons` (e.g. `1011-2526`, for findings.json) |
| Build JSON           | `uv run gg-tracker build [--season 2627] [--out site-data] [--require-findings]` (findings.json needs every completed season's CSVs) |
| Run backtest         | `uv run gg-tracker backtest --rule docs/examples/rule-season-averages.json [--seasons 1011-2526] [--json]` |
| Export JSON Schema   | `uv run gg-tracker schemas` (writes `schemas/`) |
| Fixtures             | `uv run gg-tracker fixtures [--now ISO] [--window weekend\|midweek] [--out site-data]` (needs `FOOTBALL_DATA_ORG_TOKEN` in the env; 4 requests, ≥7 s apart; an unmapped team fails: update `fixtures/team_maps/football-data.org.json`) |
| Validate site JSON   | `uv run python scripts/publish_data.py validate site-data` |
| Schema guard (CI on PRs) | `uv run python scripts/schema_guard.py [--base origin/main]` |
| Update data branch   | `gh workflow run update-data.yml [-f dry_run=true] [-f skip_completeness=true]` |
| Update fixtures      | `gh workflow run update-fixtures.yml [-f dry_run=true] [-f now=2026-12-18T00:00:00Z]` (needs the `FOOTBALL_DATA_ORG_TOKEN` secret; `now`, UTC with `Z`, republishes a window from its start, played matches included) |
| Completeness check   | `uv run python scripts/check_results_complete.py --site site-data --fixtures <data-branch fixtures.json> [--now ISO]` |
| Gen TS types         | `pnpm gen:types` (from `schemas/`; CI: `pnpm check:types`) |
| Web install / dev    | `pnpm install && pnpm dev` (http://localhost:5173/gg-tracker/) |
| Web lint / types     | `pnpm lint` (Biome; fix: `pnpm --filter gg-tracker-web format`) and `pnpm typecheck` |
| Web tests / build    | `pnpm test && pnpm build` |
| Bundle budget        | `pnpm --filter gg-tracker-web size` (after `pnpm build`; budget in `apps/web/bundle-budget.json`) |
| E2E + axe (a11y)     | `pnpm e2e` (builds `dist-e2e/`, stages the golden fixtures with `stage_site_data.py`, runs Playwright on `vite preview` :4173; ADR-0010). First time: `pnpm --filter gg-tracker-web exec playwright install chromium` |
| OG image             | `pnpm --filter gg-tracker-web og:image` (renders `apps/web/assets/og-image.svg` to `public/og.png`) |
| Deploy site (Pages)  | `gh workflow run pages.yml` (live: https://psyrrasg.github.io/gg-tracker/) |
| Build + check packages | `uv build --package gg-tracker-mcp --out-dir dist/mcp && uv run python scripts/check_dist.py check dist/mcp --package gg-tracker-mcp` (same for gg-tracker-stats; CI job `packages`) |
| Release (PyPI)       | Tag `gg-tracker-stats-vX.Y.Z`, then `gg-tracker-mcp-vX.Y.Z` (owner approves each). Rehearse: `gh workflow run release.yml -f package=… -f testpypi=true`. Steps: `docs/RELEASING.md` |
| Run MCP server       | `uv run gg-tracker-mcp` (stdio; registered as `gg-tracker` in `.mcp.json`). Local data: `GG_TRACKER_DATA_URL=<dir or http://localhost…>`. Inspect: `npx @modelcontextprotocol/inspector@2.18.0 uv run gg-tracker-mcp` |
| MCP tests            | `uv run pytest apps/mcp` (golden fixtures, in-memory client session) |
| Weekly facts         | `uv run python scripts/weekly_facts.py --data <data-branch clone with history> --out facts.json [--now ISO]` |
| Grounding check      | `uv run python scripts/report_grounding.py report.md --facts facts.json [--tool-outputs tool_outputs.json]` |
| @claude gate tests   | `uv run pytest scripts/tests/test_claude_gate.py scripts/tests/test_claude_workflow.py` (the real `if:` conditions on sample events) |
| CI on a branch       | `gh workflow run ci.yml --ref <branch>` (for commits pushed by @claude, which don't start CI) |
| Weekly report (CI)   | `gh workflow run weekly-report.yml -f dry_run=true [-f model=…]`, then `gh run watch`; without `dry_run` it opens a report PR (close and reopen it to run CI). Uses the owner's Claude plan |
| MCP evals            | `uv run python evals/run.py [--only id,...] [--model haiku] [--repeat N]` (`claude -p` on golden data; **uses the owner's Claude plan**, never in CI; report in `evals/results/`) |

## Code conventions

- Python: full type hints, clean under `mypy --strict`, with no bare `Any` and no
  `type: ignore` unless a comment says why.
- Keep stats functions pure, taking match data in and returning results. Keep
  I/O (httpx, file writes) at the edges.
- httpx calls set explicit timeouts and a generic User-Agent. Cache downloaded
  CSVs and be polite to football-data.co.uk.
- Validate external data (CSV rows) through Pydantic models at the boundary, and
  fail loudly on schema drift.
- Use Hypothesis property tests for stats invariants, for example: GG% + NG% = 100,
  run lengths sum to matches played, and goals for in a league equal goals against.
- The JSON output carries a `schema_version`. Bump it on breaking changes.
- Producers strict, consumers ignore unknown fields (ADR-0005 amendment 2): export models
  keep `extra="forbid"`; readers check `schema_version`, then `model_validate(..., extra="ignore")`.
- TS: `strict` on, no `any`, and components get Testing Library tests.
- Web data: always load through `src/data/loader.ts` (checks `schema_version`, throws
  `DataError`); types come only from `src/types/generated.ts`. Weekly reports load
  through `src/data/reports.ts` and render only with `ReportMarkdown` (no raw HTML).
- pnpm 12 asks before a dependency may install agent skills or run scripts; the answers
  live under `permissions:` in `pnpm-workspace.yaml`. Deny by default and ask the owner.
- Workspace packages are named `gg-tracker-*`. Check that a name is free on PyPI before
  you create a package; this guards against dependency confusion (ADR-0002).

## Git workflow

- Branches: `feat/…`, `fix/…`, `chore/…`, `docs/…`, `ci/…`, all from `main`.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/),
  for example `feat(stats): add GG run lengths`.
- `main` is protected. Changes go in by PR with **squash merge**, and CI must pass.
- Tags `gg-tracker-stats-vX.Y.Z` and `gg-tracker-mcp-vX.Y.Z` trigger PyPI releases
  (`release.yml`, ADR-0012); stats first. Only the owner tags and approves releases.

## Working rules for Claude

- **Plan before large changes.** Outline the approach first for anything
  multi-file or architectural.
- **Tests come with every change.** Test-first is preferred. Never leave a change untested.
- **Never commit to `main`. Never force-push.** Work on a feature branch.
- **Never commit secrets** such as `.env` files, tokens or API keys. Secrets live in
  GitHub Actions secrets only.
- **Least privilege.** The MCP server and any agent stay **read-only**: no
  writes, no shell, no network beyond fetching our public JSON. Workflow
  `permissions:` are minimal and set per job.
- **Ask before adding a new dependency**, Python or JS, and say why it's needed.
- **Prefer small, focused PRs.** One concern per PR.
- **Cost limit:** everything must run on the owner's Claude Pro plan and the free
  GitHub tiers (Actions, Pages, GHCR). No paid APIs, no paid hosting, no
  always-on servers.
- Follow the honesty principle above in all generated text, including reports and
  tool descriptions.

## Claude Code setup

**Permissions** (`.claude/settings.json`, committed): tests, ruff, mypy, `uv sync` and
read-only git (plus `git switch`/`git add`) run without a prompt. Reading `.env*` and
`~/.ssh`, force-push, push to `main`, `rm -rf` and curl/wget piped to a shell are denied.
Personal overrides go in `.claude/settings.local.json` (gitignored).

**Hooks** (`.claude/hooks/`, stdlib Python): `guard_bash.py` (PreToolUse) blocks sudo,
`rm -rf`, force-push, push to `main` and curl-to-shell, and tells Claude why. It
understands quotes and heredocs (quoted text is data, not a command) and still checks
`$( )`, backticks, `bash -c` and `eval`. `format_python.py` (PostToolUse) runs ruff
format and `ruff check --fix` on each edited `.py` file (`uv run --no-sync`). It blocks
only on real lint findings; if ruff can't run, it reports that without blocking.
Hook tests run as part of `uv run pytest`.

**@claude on GitHub** (`claude.yml`, ADR-0014): only PsyrrasG can use it, and only on
issues and on PRs from this repository (never forks). Write `@claude` and the task in an
issue or PR comment, a review comment or a review (for example "@claude add a test for
the empty-season case"). It answers in a comment, and when it changes code it commits on
the PR's branch (or a `claude/…` branch for an issue). Its tools: edits in the checkout,
`uv run pytest/ruff/mypy`, `pnpm test/lint/typecheck/build`, `git status/diff/log`; no
other shell, no web; at most 30 turns. It follows this file. Its commits don't start CI:
run `gh workflow run ci.yml --ref <branch>`, or close and reopen the PR. Model:
`claude-sonnet-5-5`, or the repo variable `CLAUDE_PR_MODEL`. Each mention uses the
owner's Claude plan, and nothing runs when a PR opens.

**Playwright MCP** (`.mcp.json`, pinned `@playwright/mcp`): a headless Chromium for
checking the dev site visually. It may only open `localhost:5173`, `127.0.0.1:5173` and
`127.0.0.1:4173` (`pnpm dev` / `vite preview`), with an isolated profile. Allowed tools:
navigate, snapshot, screenshot, resize, click, hover, press key, wait, console, tabs,
close, install. Denied: `browser_evaluate`, `browser_run_code_unsafe`,
`browser_file_upload`. Screenshots and snapshots go to `.playwright-mcp/` (gitignored).
One-time setup on WSL/Ubuntu: `npx playwright install chromium` (the version
`@playwright/mcp` pins) and `sudo apt-get install libnss3 libnspr4 libasound2t64`.

## Docs

- **ADRs** (`docs/adr/NNNN-short-title.md`): write one for any significant
  decision such as architecture, a new dependency category, or data-storage choices.
  Use the format Context, Decision, Consequences.
- **Dev log** (`docs/how-this-was-built.md`): add a short entry per stage or
  notable PR. Cover what was built, how Claude Code was used, and what went wrong.
- Keep `docs/ROADMAP.md` current. Tick off deliverables as they land.
