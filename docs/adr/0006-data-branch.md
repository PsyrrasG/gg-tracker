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


## Amendment 2 (2026-12-19): two writers, results at the end of each window

Step 8.3 publishes `fixtures.json` (ADR-0015) on the same branch and moves the results
update to the morning after each window closes.

- **Two workflows write the branch.** `update-data.yml` publishes the results files
  (`index.json`, `leagues/`, `matches/`, `findings.json`) with `publish_data.py sync`.
  `update-fixtures.yml` publishes `fixtures.json` with `publish_data.py sync-fixtures`.
  Each one replaces only its own files, plus the shared README, and commits only on a
  real change (`generated_at` ignored). `sync` deletes and copies exactly the files
  `data_files()` lists, and `fixtures.json` is deliberately not one of them, so a results
  run never drops the fixtures. Tests pin this in both directions. `sync-fixtures`
  refuses a checkout without `index.json`: the fixtures workflow never creates the
  branch.
- **One concurrency group, `data-branch`,** shared by both workflows with
  `cancel-in-progress: false`, so they never push at the same time. GitHub keeps at most
  one *pending* run per group, and a newer pending run replaces it. The schedules are 90
  minutes apart and a run takes a few minutes, so only several manual runs stacked up
  could lose one; rerun it if so.
- **Schedule.** Results run Tuesday and Friday at 06:17 UTC; Monday's run is gone.
  Tuesday closes the weekend window (Fri–Mon) and Friday the midweek one (Tue–Thu). The
  windows end at London midnight, which is 00:00 or 23:00 UTC, so 06:17 is after the end
  all year, even though GitHub's cron can't follow summer time. Fixtures follow at
  07:47 UTC.
- **Completeness check.** Before validating, the results build fetches the
  `fixtures.json` currently on the branch (read-only, through the contents API). That
  file lists the window that just ended. `scripts/check_results_complete.py` then
  requires every league fixture not marked postponed to have a match in the new
  `matches/{code}.json` with the same home and away team, on a London date inside the
  window. If any is missing, the build fails before the upload, nothing is published,
  the step summary lists the matches, and the `data-pipeline` issue links the run. The
  check is skipped with a notice in three cases: no file yet (the first run), a window
  that hasn't ended (a manual run mid-window), or a window that ended more than 8 days
  ago (fixtures publishing has stopped, which its own issue reports). A manual run with
  `skip_completeness` publishes anyway. That is for a match postponed or abandoned after
  the fixtures were published, which football-data.org may still list as scheduled. The
  summary and the commit message then say the check was skipped.
- **Separate failure issues.** `pipeline_issue.py` closes its issue when a run
  succeeds, so the fixtures workflow uses its own kind and label, `fixtures-pipeline`.
  Otherwise its 07:47 success would close the issue that a 06:17 completeness failure
  had just opened.
- **Staging.** `stage_site_data.py` copies `fixtures.json` when present, refusing a
  `schema_version` other than `schemas/fixtures.schema.json`'s. Without it, the
  Fixtures page says none are published yet.

**Trade-off:** a Tuesday run fails if football-data.co.uk hasn't added Monday night's
results by 06:17 UTC, and then Saturday's and Sunday's results wait too. We chose a
complete round over a partial one. The issue makes the delay visible, and a later
manual run recovers.

---

*Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. This is descriptive statistics, not betting advice. If you bet, only stake
what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).*
