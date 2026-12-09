# ADR-0006: Publish the site JSON to an orphan `data` branch

- **Status:** Accepted
- **Date:** 2026-12-09

> Related: [ADR-0001](0001-static-site-build-time-computation.md) (static site,
> build-time computation), [ADR-0005](0005-json-data-contract.md) (the JSON contract
> and deterministic output).

## Context

`gg-tracker build` writes `index.json` and `leagues/{code}.json` (about 160 KB in
all). A scheduled workflow will rebuild them after each round of matches. The web
app's Pages build and the MCP server need a stable place to read the current files.
The weekly report (Stage 5) needs to see what changed between updates.

`main` is protected: changes go in only by squash-merged PR with CI passing. Until now
`site-data/` was gitignored and nothing was published.

We considered four options:

1. **Commit the JSON to `main`.** Every update would need a PR, or a bot exception to
   branch protection. Three bot PRs a week would bury code history in data diffs,
   and an exception would weaken the rule that protects the code.
2. **Attach the JSON to a GitHub release.** Releases are meant for versioned
   software. Replacing assets in place loses history, and a release per update
   clutters the releases page. There is also no diff between updates.
3. **Keep no storage**, and rebuild from the CSVs wherever the data is needed. Every
   consumer (Pages build, MCP server, report job) would then fetch from
   football-data.co.uk itself. That is less polite to the source and gives no record
   of what was published when.
4. **An orphan `data` branch** that holds only the generated JSON.

## Decision

The `update-data.yml` workflow publishes the JSON to an orphan branch named `data`.
It holds no code and shares no history with `main`.

- **Layout:** `index.json`, `leagues/*.json` and a `README.md` (copied from
  `docs/data-branch/README.md`) with the data credit and the responsible-gambling
  note, all at the branch root.
- **Only real changes are committed.** The export is deterministic (ADR-0005), so a
  rebuild with no new matches differs only in `generated_at`.
  `scripts/publish_data.py sync` compares the files with `generated_at` ignored, and
  leaves the branch alone if nothing else changed. Every commit on `data` is
  therefore a real update. The commit messages name the season, the date range
  covered and the match count per league, so `git log data` is a record of data updates
  the weekly report can read.
- **Validated before publishing.** The build job checks every file against `schemas/`
  before anything is pushed.
- **Raw CSVs are never committed**, on any branch. They are football-data.co.uk's
  files. We publish only statistics derived from them, with credit to the source
  in the JSON (`source.credit`), in the branch README and in every commit message.
- **Least privilege.** The build job, which installs dependencies and talks to
  football-data.co.uk, has a read-only token. Only the publish job has
  `contents: write`. That job installs nothing and runs only a standard-library script
  on the runner's Python. It never force-pushes, so if anything goes wrong, the push
  fails rather than rewriting history.
- **First run:** if `data` does not exist, the workflow creates it with
  `git switch --orphan data`.

## Consequences

- **`main` stays protected and code-only.** No bot exception to the ruleset, and no
  data commits in the code history.
- **Data history is cheap to read:** `git log --stat origin/data`, or a diff between
  any two updates.
- **Consumers read the branch.** For example
  `https://raw.githubusercontent.com/PsyrrasG/gg-tracker/data/index.json`, or the Pages
  build checks out `data` next to `main`.
- **Pushes made with `GITHUB_TOKEN` don't trigger other workflows** (GitHub's guard
  against loops). A `push` trigger on `data` would never fire for these updates. When
  the Pages deploy lands in Stage 3, it must be a reusable workflow (`on:
  workflow_call`) that `update-data.yml` calls after a successful push, rather than
  one that listens for pushes.
- **The branch grows** by roughly one small diff per update, about 100 commits a
  season. That is negligible. If it ever matters, the branch can be squashed. That
  would be a deliberate, owner-run force-push, never one done by the workflow.
- **Branch rules:** the `protect-main` ruleset targets only `main`, so the workflow can
  push to `data`. Protecting `data` later (for example blocking deletion and
  force-push) is fine, as long as `github-actions[bot]` can still push to it.
- **Schema changes:** a `schema_version` bump is published like any other update.
  Readers pinned to the old version reject the new files (ADR-0005), so consumers must
  be updated in the same release.

## Amendment 1 (2026-12-09): how the site deploy is triggered

`pages.yml` builds `apps/web` from `main`, copies the `data` branch's `index.json` and
the league files it lists into `dist/data/` (`scripts/stage_site_data.py`), and deploys
to GitHub Pages at https://psyrrasg.github.io/gg-tracker/. The site reads its data at
`/gg-tracker/data/`, same-origin. It runs when:

- **The site changes:** a push to `main` touching `apps/web/**`, `schemas/**`, the
  pnpm files, `.node-version`, `scripts/stage_site_data.py` or `pages.yml` itself.
- **The data changes:** `update-data.yml` calls `pages.yml` through `workflow_call`
  from its `deploy-site` job, but only when `publish` actually pushed. A dry run or a
  run with nothing new doesn't redeploy. This is the route that Consequences above
  required, because a push made with `GITHUB_TOKEN` doesn't trigger `pages.yml`.
- **Manually:** `gh workflow run pages.yml`.

**Guards:**

- The `pages` concurrency group runs one deploy at a time, and queued deploys wait.
- The `github-pages` environment only accepts deploys from `main`.
- `pages: write` and `id-token: write` exist only on the deploy job (and are granted
  to `deploy-site` so it can pass them on).
- The build fails with a clear message if the `data` branch or its `index.json` is
  missing, or if a listed file is missing.
- After deploying, a smoke check fetches the live `data/index.json` and checks its
  `schema_version`.
- A failed deploy started by `update-data.yml` opens or updates the `data-pipeline`
  issue.

**Schema bumps go in a safe order.** The staging step refuses data whose
`schema_version` differs from `schemas/` on `main`. After a bump, the push to `main`
fails at staging and leaves the old site live, which still reads the old data. The
next `update-data.yml` run republishes the data with the new version (a real change,
so it's committed) and calls the deploy. The site and its data therefore change
together, and the site never serves data it can't read.

---

*Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. This is descriptive statistics, not betting advice. If you bet, only stake
what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).*
