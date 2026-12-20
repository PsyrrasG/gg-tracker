# How this was built

A dev log for **gg-tracker**: one entry per stage or notable PR. Each entry covers what was
built, how Claude Code was used and what went wrong, and ends with a **My notes** section
for the owner's own reflections.

The plan is in [ROADMAP.md](ROADMAP.md), and the decisions are in [adr/](adr/).

---

## Stage 0: Setup and Claude Code config (2026-12-07)

### What was built

- **[#1](https://github.com/PsyrrasG/gg-tracker/pull/1), Stage 0 setup:**
  - `CLAUDE.md` and the ROADMAP
  - a uv workspace with the stats package skeleton
  - Claude Code settings and hooks (with tests)
  - a CI workflow, Dependabot, `SECURITY.md` and a PR template
- **[#2](https://github.com/PsyrrasG/gg-tracker/pull/2), package rename:** `ggstats` became
  `gg-tracker-stats` to avoid a PyPI name collision, recorded in
  [ADR-0002](adr/0002-rename-ggstats-to-gg-tracker-stats.md).
- **[#3](https://github.com/PsyrrasG/gg-tracker/pull/3), hook fixes:** the bash guard now
  understands quotes and heredocs, and the format hook stops misreporting `uv` errors.
- **This wrap-up:** [ADR-0001](adr/0001-static-site-build-time-computation.md) (static
  site, build-time computation), this log and the ROADMAP check-offs.
- **Repo settings:**
  - the ruleset `protect-main` requires a PR and the `python` check, and blocks
    force-push and deletion
  - squash merge only, and branches are deleted on merge
  - private vulnerability reporting is on

### Environment (WSL)

- Ubuntu 26.04.1 LTS on WSL2 (kernel 6.18), with the repo on the Linux filesystem
  (`~/code/gg-tracker`)
- **uv** 0.13.13 manages the Python toolchain. Python 3.13 is pinned by
  `.python-version`, and dependencies are locked in `uv.lock`.
- **git** 2.53 and the **GitHub CLI** 2.46, used for PRs, checks, run logs and API lookups
- **Node** 26.14 via fnm and **pnpm** 12.26, installed and ready for the web app in Stage 3

### How Claude Code was used

- **Always-loaded context:** `CLAUDE.md` holds the project rules (the honesty principle,
  least privilege, the git workflow), so every session starts from the same constraints.
- **Plan before acting:** every multi-file change, such as CI, the rename or the hook
  rewrite, started in plan mode with a written plan to approve. Open questions were asked
  up front, for example which branch to use, whether to enable vulnerability reporting
  and what to rename the CLI to.
- **Permissions:** `.claude/settings.json` lets tests, ruff, mypy, `uv sync` and read-only
  git commands run without a prompt. It denies reading `.env*` and `~/.ssh`, force-push,
  pushing to `main`, `rm -rf` and curl piped into a shell.
- **Hooks:**
  - `guard_bash.py` (PreToolUse) blocks dangerous shell commands and explains why.
  - `format_python.py` (PostToolUse) runs ruff on each edited Python file.
  - Both have their own pytest suite.
- **Verify, don't guess:**
  - GitHub Action SHAs were looked up with `gh api` instead of being written from memory.
  - The workflow was linted with actionlint (via `uvx`, no Docker).
  - CI steps were run locally before pushing.
  - A Dependabot failure was diagnosed from the run log rather than guessed at.

### What went wrong

1. **The hooks raised false positives. Lesson: they are a guardrail, not a sandbox.**
   - The bash guard blocked a harmless `gh pr create`, because the PR description, in a
     quoted heredoc, *mentioned* `rm -rf`. The guard split commands on characters like
     `` ` ``, `(` and newlines before it understood quotes, so quoted text looked like a
     command.
   - The format hook blocked an edit as "ruff found unfixable issues" when the real cause
     was `uv run` failing to sync in the middle of a rename.
   - Both were fixed test-first in #3:
     - the guard now parses quotes and heredocs, and still checks `$( )`, backticks,
       `bash -c` and `eval`
     - the format hook runs `uv run --no-sync` and blocks only on real lint findings
   - The bigger lesson is that a hook is a **guardrail against mistakes, not a sandbox**.
     It has documented blind spots, such as wrappers like `env`/`xargs` and scripts on
     disk, and a determined command could get past it. Safety comes from the layers
     together: deny rules, the hook, branch protection on `main`, least-privilege CI and
     human review of every PR.
2. **Package rename. Lesson: dependency confusion is real.**
   - Dependabot's first `uv` run failed. It looked up our local workspace package
     `ggstats` on PyPI and found an **unrelated project with the same name**, then tried
     to "upgrade" to it.
   - We were safe only because uv pinned the package to the workspace. Any tool that
     resolved the name from PyPI would have installed a stranger's code, and we could
     never have published under that name.
   - We renamed the package to `gg-tracker-stats` (import `gg_tracker_stats`), made
     Dependabot ignore `gg-tracker*`, and set a rule: **check a package name on PyPI
     before creating it.** Details are in
     [ADR-0002](adr/0002-rename-ggstats-to-gg-tracker-stats.md).
3. **A smaller one: leftovers after the rename.**
   - After pulling the rename, git left an untracked `packages/ggstats/` folder that held
     only ignored `.pyc` caches.
   - It was removed with a dry run first (`git clean -ndX packages/ggstats`), then
     `git clean -fdX` on that path only.

### My notes

<!-- Your own reflections on Stage 0: what surprised you, what you'd do differently,
     what you learned about working with Claude Code. -->

---

## Stage 1: gg-tracker-stats core

### Step 1.1: data models and CSV loading (2026-12-08)

#### What was built

- `models.py`:
  - `League`, a string enum of the football-data.co.uk division codes (`E0`, `SP1`,
    `I1`, `D1`) with display names
  - `Match`, an immutable Pydantic v2 model that rejects unknown fields and checks
    the season (`"2024-25"`), team names and half-time vs full-time goals
  - `total_goals` and `is_gg` helpers on `Match`
- `loader.py`:
  - `load_matches(path, league, season)` reads a season CSV with the stdlib `csv`
    module and uses only the columns it needs
  - it accepts `dd/mm/yyyy` and `dd/mm/yy` dates and skips unplayed rows
  - it raises a `MatchDataError` that names the file, line, column, value and fixture
  - a missing required column fails straight away, as schema drift
- Hand-made fixtures:
  - one covers an unplayed match, a two-digit year, a missing kickoff time, a missing
    half-time score and a blank padding row
  - another holds a malformed row
- 128 tests with 100% coverage of `gg_tracker_stats`. Hypothesis property tests cover
  `is_gg` and `total_goals`, plus a lossless CSV round trip.
- Pydantic is the first runtime dependency (approved up front).

#### How Claude Code was used

- **Test-first, with a review gate:** Claude wrote the tests and fixtures, ran them to
  confirm they failed only because the modules were missing, and listed the design
  choices the tests fix (field names, season format, which columns are required, how
  errors look). Implementation started only after approval.
- **Coverage as a check, not a goal:** the coverage report found one branch with no
  test (a well-formed but impossible time like `25:00`), so a test case was added for it.

#### What went wrong

- The format hook blocked the first draft of `models.py` on ruff's `SIM102` (nested
  `if`). This is the hook working as intended: the finding was real and fixed straight
  away.
- A small trap avoided: a Pydantic field named `date` annotated with `date` clashes with
  the type name, so the models import `datetime as dt` and annotate `dt.date`.

#### My notes

<!-- Your own reflections on step 1.1. -->

Why this project: I wanted to test a betting strategy I'd had in mind for a while ("a team that blanked is due a goal") with proper data analysis, and to get practical experience with LLMs, agents and MCP by building something real with Claude Code.

### Step 1.2: downloading season data (2026-12-08)

#### What was built

- `fetch.py`: `fetch_season(season, leagues, dest_dir)` downloads each league's CSV to
  `data/raw/{season}/{code}.csv` with httpx and returns one result per league
  (downloaded, not modified or failed). It is polite to a free service:
  - a 30s timeout and an identifying User-Agent on every request
  - conditional requests: `If-Modified-Since` comes from the saved file's mtime, a 304
    keeps the file, and the mtime is set from the server's `Last-Modified`
  - a 1s pause between files
  - up to 3 retries with exponential backoff (1s, 2s, 4s), only on network errors and
    5xx responses, using a hand-written loop with no retry library
  - atomic writes: download to a temp file, sync it to disk, then rename it into place
- `data/raw/` is gitignored, and `.gitattributes` stops git rewriting line endings in
  test fixtures.
- `tests/fixtures/snapshot_2026-12-03/`: the real 2026-27 CSVs for all four leagues
  (500 matches), cut at 2026-12-03, with a README crediting football-data.co.uk. Tests
  pin the match counts and the cutoff.
- httpx is now a runtime dependency (approved up front). All tests use
  `httpx.MockTransport`, so the suite never touches the network.

#### How Claude Code was used

- **Test-first again:** the tests covered 200, 304, retry then success, 404 without a
  retry and a dropped connection mid-download, and failed before `fetch.py` existed.
- **Injected side effects:** `fetch_season` takes an optional `client` and `sleep`, so
  tests check retry timing exactly (`[1.0, 2.0, 4.0]`) without waiting.
- **One real run, then checks:** the 2026-27 download was loaded through
  `load_matches` (539 matches, no errors) before the snapshot was cut. The snapshot
  script copies lines byte for byte, and each file was checked to be an exact prefix of
  its download.

#### What went wrong

1. **The real run failed on a redirect.** Every request got a `302` from
   `www.football-data.co.uk` to `football-data.co.uk`, and httpx doesn't follow
   redirects by default. Rather than turn on redirect-following (which would let the
   client be sent to any host), `BASE_URL` now uses the canonical host, and any future
   redirect fails loudly and names its target. MockTransport tests could never have
   caught this; it needed one real request.
2. **Downloaded files were private (0600).** `tempfile.mkstemp` always creates
   owner-only files, and the rename keeps that mode. Found by looking at `ls -la` after
   the real run, and fixed test-first: the file is now set to 0644 before the rename.

#### My notes

<!-- Your own reflections on step 1.2. -->

### Step 1.3: team statistics (2026-12-08)

#### What was built

- `stats/team.py`: `league_team_stats(matches)` and `team_stats(matches, team)` return
  Pydantic `TeamStats` with three views (all, home, away). Each view has matches,
  GG/NG counts, goals for and against (totals and per match), `gg_pct` (0 to 100), the
  current GG/NG run, the last 5 outcomes (newest first), and the current no-score and
  no-concede streaks. `last_match` gives the opponent, venue and score from the team's
  side.
- One shared `_view_stats` function computes all three views. Matches are sorted by
  date, then kickoff time. Floats keep full precision, and a view with no matches has
  `None` averages rather than a made-up zero.

#### How Claude Code was used

- **Test-first:** unit tests, regression tests on the 2026-12-03 snapshot (Arsenal and
  Brighton, every view) and Hypothesis property tests were written and seen failing
  before `team.py` existed.
- **Hand-checked expected numbers:** before writing code, Claude listed both teams'
  13 matches from the snapshot and checked each expected figure by hand. The brief said
  to stop and show the matches if any number disagreed; none did.
- **Properties:** GG + NG = matches, home + away = all, runs, streaks and last-5 stay
  within matches played, and each team's goals for equal what its opponents conceded.
  Whole-number totals were added to the models so these checks are exact, not float
  comparisons.

#### What went wrong

1. **Unit ambiguity.** The brief gave `gg_pct` as "5/13", but CLAUDE.md's
   "GG% + NG% = 100" implies a percentage. It is stored from 0 to 100 and flagged for
   review rather than chosen silently.
2. **Droughts are half done.** Current streaks landed; the longest streak in a season
   is still open on the roadmap.

#### My notes

<!-- Your own reflections on step 1.3. -->

### Step 1.4: league statistics (2026-12-08)

#### What was built

- `stats/league.py`: `league_overview(matches)` returns matches, last date, GG %,
  goals per match, over 2.5 %, home win / draw / away win %, and for GG and NG runs the
  longest length, the team(s) holding it and the average run length over all teams.
  `gg_by_matchday(matches)` returns matches, GG count, GG %, teams done and whether
  each matchday is complete.
- `stats/team.py` now exposes `runs()` and `chronological()`, shared by both modules.
  Team stats take their current run from `runs()` too.
- ADR-0003 records how matchdays are derived (the later of the two teams' game
  numbers) and where that differs from official rounds.

#### How Claude Code was used

- **Numbers checked before tests:** a throwaway script recomputed every figure in the
  brief from the snapshot for all four leagues. The brief said to stop and show the
  matches if any disagreed; none did.
- **Test-first:** unit tests, snapshot regression tests for all four leagues and
  Hypothesis property tests (H + D + A = 100, percentages in range, matchday matches
  sum to the total, longest run ≥ average, complete matchdays form a prefix, no gaps
  in matchday numbers) were seen failing before `league.py` existed.

#### What went wrong

1. **Tests for an impossible case.** Claude first wrote two tests for a matchday with
   no matches, then worked out that one can't exist: the first match in which any team
   plays its n-th game always lands on matchday n. One draft assertion was even
   written so it could never fail (`… or …`). Both tests were replaced before any code
   ran, and the no-gaps fact became a property test and part of ADR-0003.
2. **Derived matchdays aren't official rounds.** In the La Liga snapshot, postponed
   games give some matchdays 8, 9, 11 or 12 matches. Totals still add up; ADR-0003
   documents the limit instead of hiding it.

#### My notes

<!-- Your own reflections on step 1.4. -->

### Step 1.5: backtesting (2026-12-08)

#### What was built

- `backtest.py`: JSON-serialisable rules (`Rule`, `SideRule`, `StreakRange`) with
  strict average thresholds (`gf_per_match_above`, `ga_per_match_above`), inclusive
  streak ranges, an NG-run minimum and a choice of all-match or same-venue records.
  `evaluate_season` judges each match on the teams' earlier matches only, and
  `run_backtest` reports selected, hits, hit rate, Wilson 95 % interval, baseline over
  the same eligible matches and break-even odds, overall and per league and season.
- Team records come straight from `stats.team.team_stats`, so the backtest and the
  published stats can't disagree.
- An optional slow test (`pytest --run-slow`, never in CI) fetches 2010-11 to 2025-26
  for all four leagues and reproduces the earlier analysis: baseline 53.4 % GG on
  19,997 eligible matches, and "both teams > 1.5 GF and > 0.5 GA" 59.8 % on 2,116.
- ADR-0004 records the methodology, the reference figures and what the backtest can't
  tell you (odds, limits, multiple testing, drift).

#### How Claude Code was used

- **Plan mode first.** Claude wrote a plan and asked two questions before any code: whether
  records come from all matches or same-venue ones (answer: configurable per rule), and
  whether thresholds are `>` or `≥` (answer: strict, with the fields renamed to say so).
- **Hand-worked tests.** The main unit test carries a comment table of every match with
  both teams' records before kick-off, and the hit rate, baseline, break-even odds and
  Wilson interval worked out by hand.
- **No look-ahead as a property.** Hypothesis appends strictly later matches to a
  generated season and checks every earlier decision is unchanged.
- **Checking the claim, not assuming it.** With the real data cached, Claude also ran
  four "after a blank" rules. All sat at or just below the 53.4 % baseline with
  intervals overlapping it; only the season-average rule cleared it. The figures went
  into ADR-0004.

#### What went wrong

1. **Hand arithmetic slips.** The first Wilson interval for 1 of 2 in the worked
   example used a wrong square root (0.57867 instead of 0.60423), and one goals-against
   figure in the comment table was off by one. Both were recomputed and fixed before
   the tests ran.
2. **An over-strict test.** "Input order doesn't matter" compared decisions as a list,
   but two same-day matches with no kickoff time keep their input order, so reversing
   the input swapped them. Each match's decision was identical, so the test now
   compares per match.
3. **The roadmap item is bigger than the brief.** It also asks for Brier or log loss
   and calibration. It was split instead of ticked; that part is still to do.

#### My notes

<!-- Your own reflections on step 1.5. -->

### Step 1.6: JSON export and schema (2026-12-08)

#### What was built

- `export.py`: `export_site(matches_by_league, season, out_dir, generated_at)` writes
  `index.json` (schema version, season, generated time, source credit and the
  responsible-gambling note, plus one entry per league) and `leagues/{code}.json`
  (overview, GG % by matchday, and every team's all, home and away stats).
- Dedicated export models named for the contract: `IndexFile`, `LeagueIndexEntry`,
  `LeagueFile`, `LeagueOverview`, `MatchdayStats`, `TeamStats`, `VenueStats`, `Run`,
  `RunRecord`, `LastMatch`. They copy from the internal models by field name, so an
  internal rename fails loudly instead of quietly changing the files.
- `schemas/index.schema.json` and `schemas/league.schema.json` (Draft 2020-12),
  generated from the models, committed, and regenerated with
  `uv run python -m gg_tracker_stats.export schemas`.
- Golden files for the 2026-12-03 snapshot in `tests/fixtures/expected/`.
- ADR-0005 covers the data contract. `jsonschema` and `types-jsonschema` were added
  as dev-only dependencies, approved up front.

#### How Claude Code was used

- **Plan mode with three questions:** whether to add `jsonschema` (yes, dev-only),
  where the schemas live (repo root) and what form `schema_version` takes (integer 1).
- **Tests:** byte-for-byte golden files, validation of every file with an independent
  validator, negative schema checks (wrong version, missing field, extra field), a
  schema drift test that names the regenerate command, determinism with shuffled
  input, and unit tests for key order, full-precision floats, UTF-8, `\n` and the
  UTC `Z` timestamp.
- **Golden files reviewed by a person.** The code generated them, so they prove
  nothing until checked. Claude showed the Premier League file next to the figures
  already pinned in `test_team.py` and `test_league.py`, and committed it only after
  approval.

#### What went wrong

1. **Untyped dependency.** `mypy --strict` failed on `import jsonschema` because it
   ships without type hints. The choice between the typeshed stubs and a mypy override
   went back to the owner: `types-jsonschema` was added (dev-only).
2. **Contract names leaked from Python.** The first schemas used class names like
   `ViewOut` and `TeamOut`, which would have become the TypeScript type names. Claude
   flagged this during review, and the owner chose new names before anything depended
   on them. The drift test failed straight after the rename, as intended. The golden
   data files didn't change, since type names appear only in the schemas. A new test
   pins the names.

#### My notes

<!-- Your own reflections on step 1.6. -->

### Step 1.7: the gg-tracker CLI (2026-12-09)

#### What was built

- `cli.py`: a Typer app installed as the `gg-tracker` console script, with thin
  wrappers over the library.
  - `fetch [--seasons 2627 | 1011-2526] [--league …] [--data-dir]`
  - `build [--season] [--data-dir] [--out site-data]`
  - `backtest --rule FILE [--seasons] [--data-dir] [--json]`
  - `schemas [--out]`, which replaces `python -m gg_tracker_stats.export schemas`.
- The default season is the current one (a season starts on 1 July). `backtest`
  defaults to 1011 through the last completed season, so a season in progress is
  never included.
- Errors go to stderr with exit 1 and say what to do next, for example
  "run `gg-tracker fetch --seasons 2526` first". Usage errors exit 2.
- `docs/examples/` holds two rule files (season averages, after a blank) and a
  README. `site-data/` is gitignored until Stage 2 decides where published JSON lives.
- Typer was added as a runtime dependency, approved in the brief. Version 0.29 no
  longer needs click; it brings rich, shellingham, markdown-it-py and mdurl.

#### How Claude Code was used

- **Plan mode, two questions:** whether `fetch` should accept a season range (yes; the
  owner chose `--seasons` for both `fetch` and `backtest`, with `--season` for `build`)
  and whether to gitignore `site-data/` (yes).
- **Tests on the existing contract:** `gg-tracker build` on the snapshot must
  reproduce the step 1.6 golden files byte for byte. `backtest --json` must equal a
  direct `run_backtest` call. No test touches the network: `_http_client`, `_sleep`,
  `_today` and `_now` are module-level seams that tests patch.
- **Real runs:** `fetch` got 304s for the cached season. `build` exported data up to
  2026-12-07. `backtest` on 16 cached seasons reproduced step 1.5 exactly: 59.8 % on
  2,116 matches for the season-averages rule, and 52.6 % on 6,050 after a blank.

#### What went wrong

1. **Two-digit seasons wrap around a century.** football-data's codes start at 9394
   (1993-94), so `9900-0001` has to count up from 1999. Season codes now read 90–99 as
   the 1900s. This came up while writing the range parser, before any data was
   affected.
2. **The roadmap's done-when doesn't match.** Stage 1 says `gg-tracker build` produces
   "the backtest summary", but the summary comes from `gg-tracker backtest`, and
   `build` writes only the site JSON. Claude flagged it rather than rewording it. The
   owner reworded "Done when" to match the commands and moved the idea of a
   `backtest.json` written by `build` to Stage 3, where the "Does a blank mean a goal
   is due?" page will need it.
3. **The backtest edge is not steady.** The per-season table shows the season-averages
   rule below its baseline in 2011-12 (43.1 %) and 2022-23 (52.3 %). The total hides
   that, which is why the CLI always prints the breakdown.

#### My notes

<!-- Your own reflections on step 1.7. -->

---

## Stage 2: GitHub Actions data pipeline

### Step 2.1: the data branch and `update-data.yml` (2026-12-09)

#### What was built

- **ADR-0006:** the published JSON lives on an orphan `data` branch, not on `main`,
  in a release or nowhere.
- **`.github/workflows/update-data.yml`:** runs Mon, Tue and Fri at 06:17 UTC, and on
  manual dispatch with a `dry_run` input. There are two jobs:
  - `build` (read-only token): `uv sync --locked`, `gg-tracker fetch`,
    `gg-tracker build`, validate every file against `schemas/`, then upload the files
    as an artifact.
  - `publish` (`contents: write`): check out `data`, or create it with
    `git switch --orphan`, copy the files in, and commit and push as
    `github-actions[bot]` only if something really changed.
- **`scripts/publish_data.py`:** `validate` uses jsonschema. `sync` uses only the
  standard library, so the job with the write token installs no dependencies. It
  ignores `generated_at` when comparing files and writes a commit message with the
  season, the date range and the match counts per league. There are 20 tests in
  `scripts/tests/`, and `scripts/` is now covered by pytest, ruff and mypy (CI runs
  `mypy packages scripts`).
- `ci/` was added to the branch prefixes.

#### How Claude Code was used

- Action SHAs were looked up with `gh api` (checkout v7.0.1, setup-uv v10.4.2,
  upload-artifact v7.0.2, download-artifact v8.0.2).
- The workflow was checked with `actionlint` and `zizmor`. zizmor flagged the two
  checkouts that keep credentials. They are deliberate, since the publish job has to
  push and uploads no artifacts, so they are marked with a reason.
- The publish job's steps were run locally on a throwaway clone with Python 3.12, the
  runner's system Python. The first run created the orphan branch with 6 files, and
  a rebuild that changed only `generated_at` produced no commit.

#### What went wrong

1. **"Commit only on real changes" isn't just `git diff`.** The export is
   deterministic, but `generated_at` changes on every build, so a plain diff would
   have committed three times a week for nothing. The sync step compares
   `index.json` without that field.
2. **The roadmap had planned a data PR.** Opening a PR for every update would need
   a bot exception to branch protection or a person to merge it three times a week.
   The data branch replaces that plan, and the roadmap now says so.

#### My notes

<!-- Your own reflections on step 2.1. -->

### Step 2.2: data guards (2026-12-09)

#### What was built

- **Schema guard:** `scripts/schema_guard.py` compares `schemas/*.json` with the PR's
  base branch and fails on a breaking change made without a `schema_version` bump.
  Breaking means a property or file removed, a type changed (nullability included),
  an enum or const narrowed, or a property becoming required. It runs in `ci.yml` on
  pull requests (the checkout now fetches full history). The rule is recorded in
  ADR-0005 as amendment 1. 27 tests.
- **Failure issue:** a new `report` job in `update-data.yml` runs after every run that
  wasn't cancelled. On failure it opens an issue labelled `data-pipeline` with the
  run link and the failing `job > step`, or comments on the open one. The next
  successful run, but not a dry run, comments and closes it. Only this job has
  `issues: write` (plus `actions: read` to see which step failed). The logic is in
  `scripts/pipeline_issue.py`, with 20 tests and a fake `gh`.
- **`simulate_failure` input:** fails the build at once, so the alert can be tested
  without touching the data.
- The roadmap now ticks all of Stage 2. The Pages `workflow_call` and the web parts of
  `ci.yml` moved to Stage 3.

#### How Claude Code was used

- The schemas were inspected first. Pydantic writes only local `$ref`s, nullable
  `anyOf`s, `enum` and `const`, so a small structural comparer was enough and no
  JSON-Schema-diff dependency was needed.
- The guard's tests change a Pydantic-shaped schema one edit at a time, once for
  every breaking kind and every additive kind. A further test removes a nested field
  from the real `league.schema.json`.

#### What went wrong

1. **A rename is two findings, not one.** The first test expected a renamed field to
   be reported as just "removed". The guard also reported the new name as a new
   required property, which is correct, so the test now expects both.
2. **The contract contradicted itself.** ADR-0005 says readers ignore unknown fields,
   but every schema object has `additionalProperties: false`. A consumer that
   validates against a pinned old schema would reject an additive change. That is
   recorded in the amendment, and it applies to the MCP server, which ships on its
   own.
3. **Spec gaps made explicit.** Widening an enum or making a field optional passes,
   because old files still validate, but either change can break a reader. They are
   listed as known gaps for review by hand, not hidden.

#### My notes

<!-- Your own reflections on step 2.2. -->

---

## Stage 3: React site on GitHub Pages

### Step 3.1: scaffolding `apps/web` (2026-12-09)

#### What was built

- **pnpm workspace:** `pnpm-workspace.yaml` (`apps/*`), a root `package.json` with
  `packageManager: pnpm@12.26.0` and forwarding scripts, and `.node-version` 26.14.0.
- **`apps/web` (`gg-tracker-web`, private):**
  - Vite 8 + React 19 + TypeScript 7 (strict, `noUncheckedIndexedAccess`,
    `exactOptionalPropertyTypes`), Tailwind 4, Biome 2, and Vitest 5 with Testing
    Library on jsdom.
  - `createHashRouter` with `base: '/gg-tracker/'` (ADR-0007).
- **Types:** `scripts/gen-types.ts` (run directly by Node 26, no tsx) merges the two
  schemas' `$defs` and compiles them once with json-schema-to-typescript into
  `src/types/generated.ts`, behind a do-not-edit header. `pnpm check:types` and a
  Vitest test fail if the file is stale.
- **Data loader:** `src/data/loader.ts` fetches `${BASE_URL}data/…`, checks the request,
  the JSON, the top-level shape and `schema_version`, and throws `DataError` with a
  `kind` of `network`, `http`, `parse` or `version`. `SCHEMA_VERSION` is typed from the
  generated types, so a schema bump stops compilation until the loader is updated.
- **Dev data:** a dev-server-only Vite plugin serves the golden fixtures at
  `/gg-tracker/data/`. It refuses path traversal (tested with `..`, `%2e%2e` and NUL),
  and the fixtures never reach `dist/`.
- **Page:** a placeholder home page lists the four leagues. A layout footer is always
  present, with the data credit and the responsible-gambling note. Each kind of error
  has its own friendly message and a "Try again" button.
- **CI:** a `web` job with pinned `pnpm/action-setup` v6.1.1 and `setup-node` v7.2.0,
  which reads `.node-version` and caches pnpm. Steps: frozen install, types current,
  Biome, tsc, Vitest, build.
- 29 Vitest tests.

#### How Claude Code was used

- **Plan mode first.** The plan listed exact versions. Five packages the stack needs
  weren't on the brief's allowlist (`@types/*`, `@testing-library/dom`,
  `@tailwindcss/vite`, `@vitejs/plugin-react`). Claude asked about them with the
  reason for each, and the owner approved them.
- **Read-only lookups** for versions (`npm view`) and action SHAs (`gh api`) before
  anything was installed.

#### What went wrong

1. **A dependency wanted to install agent skills.** pnpm 12 reported
   `@tanstack/react-table` as "awaiting approval" for `skills`. The package ships a
   `skills/` folder for coding agents. That's not needed, and it's not something a
   dependency should add to an agent's context, so it was denied in
   `pnpm-workspace.yaml` (`permissions:`) rather than approved.
2. **Generated type names were noisy.** Pydantic gives every property a `title`, and
   json-schema-to-typescript turned each one into an alias: `Matches3`, `Name2`, and a
   `Date` type that shadowed the global `Date`. A `$ref` with a sibling `default` or
   `description` also produced copies (`League1`, `Source1`). The generator now
   strips property titles and `$ref` siblings, and a test checks for numbered
   duplicates.
3. **Vitest ignores Vite's `base`.** `import.meta.env.BASE_URL` is `/` under Vitest.
   The loader test now builds its URL from `BASE_URL`, and a separate test pins
   `base: '/gg-tracker/'` in the Vite config.
4. **Tests assumed today's data.** The golden files are the 2026-12-03 snapshot (130
   Premier League matches), not the latest build.

#### My notes

<!-- Your own reflections on step 3.1. -->

### Step 3.2: deploying to GitHub Pages (2026-12-09)

#### What was built

- **`pages.yml`:**
  - `build` (read-only): builds `apps/web` from `main`, checks out the `data` branch
    and runs `scripts/stage_site_data.py`, then uploads the Pages artifact.
  - `deploy`: the only job with `pages: write` and `id-token: write`. It deploys to
    the `github-pages` environment and smoke-checks the live `data/index.json` for
    the expected `schema_version`, with retries for the CDN.
  - Triggers: site changes pushed to `main`, `workflow_dispatch` and
    `workflow_call`. The `pages` concurrency group doesn't cancel deploys in progress.
- **`scripts/stage_site_data.py`** (stdlib, 21 tests) copies `index.json` and the
  league files it lists into `dist/data/`, and nothing else from the branch. It fails
  clearly on a missing checkout or index, a `schema_version` other than the one in
  `schemas/`, or a missing or unsafe listed path.
- **`update-data.yml`:** `publish` now has a `pushed` output. A new `deploy-site` job
  calls `pages.yml` only after a real push, and `report` also treats a failed deploy
  as a pipeline failure.
- **Web:** `dataUrl(file, base)` is now testable. Tests pin `/gg-tracker/data/…`
  under the Pages base and check that the dev server uses the same prefix as the
  production loader. 38 Vitest tests.
- **Docs:** ADR-0006 amendment 1 (deploy triggers, guards, and the safe order for
  schema bumps); CLAUDE.md (live URL, redeploy); ROADMAP.

#### How Claude Code was used

- **Plan mode, using what was already known.** A read-only check showed Pages already
  set to "GitHub Actions", with a `github-pages` environment limited to `main`. The
  plan relied on that, so it needed no settings changes.
- **A local dress rehearsal before any push.** A worktree of the real `origin/data`
  was staged into a fresh build and served with `vite preview`. The smoke check's
  logic passed against it, with live data up to 2026-12-07.

#### What went wrong

1. **A zizmor suggestion that wasn't taken.** zizmor recommended a newer
   "self-repository" `$/` syntax for `uses: ./.github/workflows/pages.yml`. Its
   concern applies to step-level actions, which resolve from the runner's workspace.
   A job-level reusable workflow is resolved by GitHub from the same commit. The
   documented `./` form stays, with an ignore comment that gives the reason.
2. **A false alarm in the rehearsal.** `data/README.md` returned 200 from
   `vite preview`. It was the preview server's SPA fallback serving `index.html`; the
   staging step had copied no README. Pages has no such fallback.
3. **`jq` isn't installed locally.** The smoke check uses `jq`, which GitHub's runners
   have, so the local run checked the JSON with Python instead.

#### My notes

<!-- Your own reflections on step 3.2. -->

---

### Step 3.3: the team table (2026-12-09)

#### What was built

- **Routes:** `#/` redirects to `#/league/E0`; `#/league/:code` shows the season,
  "Data updated …", the league tabs and the team table. An unknown code gets a friendly
  "no league with that code" message inside the layout. The step 3.1 list page is gone.
- **The table** (TanStack Table v9, `components/team-table/`):
  - Column groups in the brief's order: All matches + GG/NG, In a row without…, Home,
    Away, Last match. For/Against show 1 decimal and GG % a whole number; sorting uses
    the full-precision values.
  - Runs are GG/NG pills, last 5 are small chips (newest first, with a spoken label),
    and "in a row" counts of 1 or more are highlighted.
  - Thick borders between groups, dashed separators before home/away "w/o", a sticky
    team column, whole-row hover, horizontal scroll in a focusable region.
  - A real `<table>` with a caption, `scope="colgroup|col|row"`, `aria-sort`, and
    `<button>`s for keyboard sorting.
- **Sort in the URL:** `?sort=<column id>&dir=asc|desc`, one column. Runs sort GG
  longest → NG longest via a signed key. Missing values sort last both ways. Bad params
  are dropped. League tabs keep the query. Sorting doesn't refetch the JSON
  (`shouldRevalidate` only on a path change).
- **Honesty note** under the table: runs and "in a row" counts describe the past; our
  backtest found they don't predict the next match.
- **Tests:** 71 Vitest tests. Every Arsenal and Brighton cell is checked against the
  golden `E0.json`, plus literals; run order, nulls last, precision, URL read/write,
  tabs and the error view.
- **Playwright MCP** (`.mcp.json`) for visual checks, limited to the local dev ports,
  with `browser_evaluate` and `browser_run_code_unsafe` denied.

#### How Claude Code was used

- **Proposed before installed.** The brief asked for the Playwright MCP proposal first;
  the owner approved a pinned, headless, origin-limited setup with a tool allowlist.
- **Library docs from the installed types.** TanStack Table v9 is new, so its API was
  read from the `.d.ts` files and its sorted row model's source, not from memory. Its
  bundled agent skills were read as reference only; the `intent install` step they
  suggest was not run (pnpm's skills prompt stays denied).
- **Looking at the real thing.** Screenshots at 1440, 2400 and 390 px, keyboard
  scrolling and keyboard sorting found three things the tests couldn't:
  1. the layout's `max-w-5xl` hid most columns even on a wide screen (now
     `max-w-screen-2xl`);
  2. once scrolled, the sticky team column had no edge, because a collapsed border
     stays with the table (now an inset shadow, and the duplicate border on the first
     group is gone);
  3. a console warning about a missing `HydrateFallback` (now a "Loading…" fallback).

#### What went wrong

1. **Header placeholders.** The first header code assumed the Team header sat in the
   top row. TanStack puts placeholders there; the fix follows its documented rule
   (skip `rowSpan 0`, render the rest with their `rowSpan`).
2. **Every sort click refetched both JSON files**, because a query change re-runs
   route loaders by default. Caught by a test that counts fetches.
3. **Getting a browser running on WSL took three tries:** the MCP server defaults to
   Google Chrome (not installed), so it now uses `--browser chromium`; Playwright's
   Chromium then needed system libraries, which the owner installed with `apt` (sudo
   stays blocked for Claude).
4. **Wrong literals in two tests** (the last team A→Z is Tottenham, not Wolves). The
   code was right; the tests now take values from the golden file where they can.

#### My notes

<!-- Your own reflections on step 3.3. -->

---

### Step 3.4: league overview and GG % by matchday (2026-12-10)

#### What was built

- **Two panels above the team table**, side by side from `md` up and stacked below:
  - **League overview:** GG matches %, goals per match, over 2.5 %, home win · draw ·
    away win %, and the longest and average GG and NG runs. Up to 3 tied teams are
    named, then "+N more" (D1 has 8 teams tied on its longest NG run).
  - **GG % by matchday:** a Recharts bar chart with a dashed line at the season GG %.
    Incomplete matchdays are hatched with an SVG pattern and outlined, and a legend
    explains all three marks. The tooltip reads "Matchday 14: 80% GG (8 of 10
    matches)", plus "Not complete: 18 of 20 teams have played it" when that applies.
- **Accessibility:** the chart's SVG has `role="img"` and a summary label
  (matchdays, lowest and highest with their matchdays, season average, incomplete
  matchdays). It stays focusable; the arrow keys step through bars with the same
  tooltip, and a sky-blue focus ring matches the table. "Show data" is a `<details>`
  with the numbers as a real table.
- **Precision rule in `src/format.ts`** (moved there from the table, so both share it),
  as the owner asked: league GG % and over 2.5 % to 1 decimal and goals per match to 2,
  because they rest on 100+ matches and small differences matter between leagues.
  Home win, draw and away win stay whole, as do team and single-matchday figures.
- **Code-split chart:** Recharts would have doubled the bundle (364 → 786 kB). The chart
  now loads lazily in its own chunk (418 kB) behind a same-height placeholder, so
  the table doesn't wait for it.
- **Tests:** 98 Vitest tests. They cover the overview KPIs against the golden E0 file,
  D1's "+5 more", the summary for E0 and SP1 (incomplete matchdays 14 and 15), the
  tooltip lines, the data table rows, the two hatched bars, empty states and the
  page order.

#### How Claude Code was used

- **The library's own source again.** Recharts 3's `Cell` is deprecated, so its
  type docs pointed to the `shape` prop instead. Reading `RootSurface` showed that a
  `role` prop replaces its default `application` role but keeps `tabIndex=0`, which
  is what lets `role="img"` and keyboard tooltips work together.
- **A probe test before the real ones.** A throwaway test checked whether Recharts
  renders under jsdom (it does) and found a real bug on the way.
- **Screenshots at 1440 and 390 px**, hovering, keyboard stepping and switching leagues
  found two things the tests couldn't (below).

#### What went wrong

1. **`reduce(Math.min)` gave "lowest NaN%".** `reduce` also passes the index and
   the array, and `Math.min` of an array is `NaN`. The probe caught it before any
   real test did; the fix wraps the call.
2. **A tooltip followed the user between leagues.** After keyboard use on Serie A,
   Bundesliga opened with "Matchday 3" showing. The chart now has `key={league code}`,
   so each league gets a fresh chart.
3. **An invisible focus ring.** Tailwind's `outline-2` takes its style from a CSS
   variable that `outline-none` on the same element had set to `none`. The fix was
   to drop `outline-none`, since browsers show focus rings only for keyboard focus
   anyway.
4. **Two tables on one page** broke the page tests' `getByRole("table")`. They now
   find the team table by its caption.

#### My notes

<!-- Your own reflections on step 3.4. -->

### Step 3.5a: the "Is a goal ever due?" findings page (2026-12-10)

#### What was built

- **`findings.json`**: a new contract file built from the 16 completed seasons, with
  the same point-in-time rules as the backtest (ADR-0008). It holds team-level rates
  after blanks, clean sheets and NG runs, each with a Wilson interval, plus the
  baseline, season-averages and after-a-blank rules, overall and per season.
- **CLI:** `fetch --missing-only`, `build --require-findings` and `completed-seasons`.
- **Pipeline:** `update-data.yml` caches the historical CSVs with `actions/cache`,
  keyed by the season range. `publish_data.py` and `stage_site_data.py` handle the new
  file.
- **`#/findings`**, linked from a new header nav. Its sections:
  - the question and a short answer;
  - three bar charts with interval whiskers and takeaways derived from the data;
  - the rule comparison;
  - a season-by-season line chart;
  - what the data can't tell you;
  - a responsible-gambling note.

  Each chart has a summary label and a "Show data" table.

#### How Claude Code was used

- **The owner reviewed the proposed JSON with real figures before any UI was built.**
  The engine reproduced ADR-0004's headline numbers exactly, which was the first check.
- **The copy is computed, not written.** The takeaways come from interval overlap, so
  a test runs them over the real 16-season file and checks that nothing says "due".
- **Playwright at 1440 and 390 px** found the clipped "100%" tick, whiskers too thin
  to read on an honest 0–100 scale, and a rule label dropped on phones.

#### What went wrong

1. **A Hypothesis property found a real bug** in `wilson_interval`. With 0 hits, the
   lower bound came out as `5.55e-17`, just above the rate of 0. The interval ends are
   now exact at 0 and n hits.
2. **The "Leagues" nav link was only current on the Premier League**, because
   `NavLink` matches its own `to` and ignores a passed `aria-current`. The header now
   uses plain `Link`s with an explicit current test.
3. **Escaping in heredoc-written tests** doubled the regex backslashes and failed six
   tests at once. That was a lesson about writing TS through shell quoting.

#### My notes

<!-- Your own reflections on step 3.5a. -->

### Step 3.5b: team pages (2026-12-10)

#### What was built

- **`matches/{code}.json`**: every played match of each league's season, with
  matchday, both teams' slugs and names, the score and GG. Teams in the league files
  get an optional `slug`, and the index gets an optional `matches_file`. Both are
  additive, so the schema guard passes (ADR-0009).
- **`slugs.py`**: slugs are made in Python only (`Nott'm Forest` → `nottm-forest`),
  unique within a league, with a Hypothesis test for format and uniqueness.
- **`#/league/:code/team/:slug`**, linked from the team table:
  - a back link and the team and league header;
  - all/home/away figures using the table's formatting rules;
  - season results newest first, with opponent links and GG/NG chips;
  - the honesty note;
  - a friendly "team not found".

#### How Claude Code was used

- **The owner checked a real matches-file excerpt before any UI was built.**
- **Cross-file tests instead of trusting the export.** A Python test and a web test
  both check that every team's last 5, home and away last 5, match count and last match
  date in the league files follow from the matches files.
- **Playwright at 1440 and 390 px** found both tables overflowing on phones. The
  figures table lost its last-5 row, which repeated the results table; the results
  table hides the weekday on narrow screens.

#### What went wrong

1. **The determinism test caught real non-determinism.** Matches with the same date
   and kickoff kept their CSV row order, so shuffled input gave a different matches
   file. `chronological()` now breaks ties by team. No published figure changed, but
   one old backtest test had picked "the first match on the 15th" and needed to name
   its match.
2. **A stale dev page** showed the team table without links after hot reload, while
   the tests passed. A full reload fixed it. Trust the tests, then reload before
   judging a screenshot.
3. **Guessed test numbers.** Arsenal's home and away counts were the other way round;
   the test now reads them from the golden file.

#### My notes

<!-- Your own reflections on step 3.5b. -->

### Step 3.6: polish (2026-12-10)

#### What was built

- **Browser e2e tests** (`apps/web/e2e`, Playwright, Chromium only) against `vite
  preview` of a production build. The golden fixtures are staged into `dist-e2e/data/`
  by the same `stage_site_data.py` the Pages deploy uses (ADR-0010). The journeys:
  `/` → E0, sorting by current run writes the URL, switching league keeps the sort,
  team and opponent links, the findings sections, and unknown league and team. Every page
  is scanned with axe (WCAG 2.1 A/AA) and fails on any violation. There is a new `e2e`
  job in `ci.yml`, which uploads the HTML report on failure.
- **Bundle budget**: `scripts/bundle-budget.ts` measures gzip sizes of the entry JS,
  the largest lazy chunk, all JS and the CSS against `bundle-budget.json`. The budget
  is today's sizes + 10 %: 121 / 118 / 254 / 4.6 kB → 134 / 130 / 280 / 6 kB. It runs
  in the `web` job and writes its table to the job summary.
- **Recharts check**: the sourcemaps show Recharts only in lazy chunks, never in the
  entry chunk, and only the parts we use (BarChart, LineChart, Bar, Line, ErrorBar,
  axes, grid, ReferenceLine). Most of the 118 kB chunk is Recharts 3's own runtime
  (redux-toolkit, immer, react-redux, decimal.js, d3), not unused charts.
- **Titles and previews**: React 19's native `<title>` gives each route its own title.
  `index.html` has static Open Graph and Twitter tags (crawlers don't run JS, and hash
  routes share one URL), a 1200×630 `og.png` rendered from an SVG with Playwright's
  Chromium (`pnpm og:image`, so no image library), and an SVG favicon.
- **README** rewritten, with a screenshot and a Mermaid architecture diagram.

#### How Claude Code was used

- **Plan first, then sizes before the budget.** Claude measured a fresh build and
  read the sourcemaps before writing any budget. The owner then chose the numbers.
- **The dependencies were asked for up front**, and kept to the two expected ones.
  Playwright also renders the OG image, so no image tool was needed.
- **The pinned Playwright MCP** took the README screenshot from the e2e preview and
  checked the per-route title in a real browser.

#### What went wrong

1. **axe failed on its first run, rightly.** Five sort buttons had an `aria-label`
   that didn't contain their visible header ("w/o scoring" vs "Matches in a row without
   scoring", and "Opponent and score" vs "Last match (date)"). That breaks WCAG 2.5.3:
   a voice-control user saying the visible words couldn't reach them. The labels now
   start with the visible text, and a Vitest test checks every sort button.
2. **A too-loose locator.** "The first link in the section with the Results heading"
   matched the back link of the page's outer section. The test now targets the
   `Results` region's table.
3. **A guessed test value again.** The unknown-team unit test uses La Liga, not the
   Premier League, so its expected title was wrong at first.
4. **Biome lints SVGs.** Both new SVGs needed a `<title>` (`noSvgWithoutTitle`).

#### My notes

<!-- Your own reflections on step 3.6. -->

## Stage 4: MCP server and tool evals

### Step 4.1: the MCP server (2026-12-10)

#### What was built

- **`apps/mcp`** is a new uv workspace member (`gg-tracker-mcp`, import
  `gg_tracker_mcp`, console script `gg-tracker-mcp`), with seven read-only tools and
  two resources over stdio (ADR-0011).
- **The data layer** (`data.py`, `source.py`):
  - It has a fixed source, the live site's `data/`. The only override is
    `GG_TRACKER_DATA_URL`, limited to localhost and local files.
  - Paths are built from the `League` enum.
  - httpx uses timeouts, no redirects and a size limit, with a 5-minute in-memory cache.
  - Errors are friendly: unreachable site, not yet published, invalid JSON, wrong format,
    another `schema_version`.
- **A tolerant reader.** Files are parsed with the exporter's own strict models via
  `model_validate(..., extra="ignore")`, so unknown fields are ignored at any depth and no
  model is duplicated. ADR-0005 amendment 2 records the rule: producers strict,
  consumers ignore unknown fields.
- **The tools** (`tools.py`) are plain async functions with Pydantic output models.
  `server.py` wires them to `MCPServer` with typed, bounded arguments, read-only
  annotations, and docstrings written for the model. `findings` uses the same verdict
  logic as the site's findings page.
- **Team matching** handles case, accents, punctuation and long forms ("Manchester City"
  → "Man City"). An unclear name gets "Did you mean" suggestions instead of a guess.
- **Tests (89):** source rules, data parsing, cache and HTTP errors through a mocked
  transport, team matching, every tool against the golden fixtures, output size, no
  "due" claims, and an in-memory MCP client session that lists and calls everything.
- **`.mcp.json`** registers the server for Claude Code against the live data.

#### How Claude Code was used

- **Plan first, two decisions for the owner.** ADR 0008 was taken (so this is 0011),
  and the owner chose the tolerant reader now rather than at PyPI time.
- **Read the installed SDK before writing code.** `mcp` 2.x renamed FastMCP to
  `MCPServer`. The source also showed the documented way to return compact text with an
  output schema (`Annotated[CallToolResult, Model]`) and which exceptions pass their
  message to the client.
- **Checked Pydantic before planning lenient models.** 2.14's `model_validate(...,
  extra="ignore")` reaches nested models, which made a second set of models unnecessary.
- **Tried it for real.** The console script ran over stdio against the fixtures and the
  live site, and from another directory exactly as `.mcp.json` starts it.

#### What went wrong

1. **A guessed MCP Inspector version** went into the README and was corrected from
   `npm view`.
2. **A resource error was swallowed.** A plain `ValueError` in a resource became the
   SDK's generic "Error creating resource". The SDK only forwards `ResourceError` /
   `ResourceNotFoundError` messages, so resources use those now.
3. **Untyped JSON in tests** failed `mypy --strict`. Then a second `conftest.py` gave
   mypy two modules named `conftest`. The MCP tests are now a package (`tests/__init__.py`)
   with a typed `mcp_golden` helper, and expected values come through the exporter's
   models.
4. **A permissions edit was blocked.** Allow-listing the new tools in
   `.claude/settings.json` was stopped by the auto-mode classifier. It's left for the
   owner to decide.

#### My notes

<!-- Your own reflections on step 4.1. -->

### Step 4.2: tool evals (2026-12-10)

#### What was built

- **`evals/`:** 10 scripted questions, one per category. They cover a team lookup, a league
  overview, screening, a multi-league comparison, an incomplete matchday, the findings, a
  typo, an ambiguous name, an unsupported league and a prediction trap.
- **Expected values from code:** `derive.py` reads every expected number, team list and
  name from the golden fixtures. `cases.yaml` refers to them by key.
- **`run.py`:** runs each case with `claude -p` (Haiku by default). Only the gg-tracker
  server is loaded, there are no built-in tools, and it reads a temp copy of the golden
  data.
- **`grading.py`:** grades deterministically. It checks that the expected tools were
  called, numbers are within a tolerance, names and wording are present, and no forbidden
  phrase appears.
- **Tests and report:** the grading is unit-tested with no Claude calls. The first report
  is in `evals/results/2026-12-10.md`.

#### How Claude Code was used

- **Planned first.** The cases and their derived values were shown to the owner and
  approved before the runner was written.
- **Read the flags from `claude --help`** instead of guessing them. That showed there is no
  max-turns flag, so the runner counts turns itself. It also showed that `--bare` accepts
  only an API key, which rules it out on a Pro plan.
- **Ran one case before the full run** to check that the flags work.

#### What went wrong

1. **The first run passed 8 of 10 cases, with every tool chosen correctly.** The findings
   answer left out the season span (2010-11 to 2025-26). The prediction-trap answer was
   honest, but the grader's regex missed the wording "made no real difference", so that
   failure is the grader's.
2. **Input tokens looked tiny (6).** The stream's `input_tokens` excludes cache reads, so
   the report now adds those in.
3. **The model added an unsupported cause.** One answer said Brighton's NG runs come from
   winning without conceding "rather than a shortage of chances". The data has no
   chances or xG figures, and the graders didn't catch it.
4. **A wrong assumption about PyYAML.** It was said to be installed already through
   another package, but it wasn't. It is now an explicit dev dependency, with
   `types-pyyaml` for mypy.

#### After the first run

- **Three changes:** the `findings` description now asks for the season span. The server
  instructions now say to explain only the returned figures, with no causes the data lacks.
  The prediction-trap check was widened, and it now forbids chances, xG and injuries as
  causes.
- **Re-run:** only those two cases were run again, and both passed
  (`evals/results/2026-12-10-findings-prediction_trap.md`). The first report is kept for
  comparison. One small slip remains that no grader catches: the answer called Brighton's
  season average "unaffected" by a drought that is part of it.
- **Team names (no new eval cases):** "Manchester" and "Atletico" now suggest the right
  pair of clubs. Full official names such as "Tottenham Hotspur", "AC Milan" and "1. FC
  Köln" now resolve. "City" no longer silently picks Man City (Hull City and Coventry City
  are in the league too). The alias table already had `manchester` and `atletico`, but an
  expanded alias only counted when it equalled a whole team name.

#### My notes

<!-- Your own reflections on step 4.2. -->

### Step 4.3: PyPI packaging and the release workflow (2026-12-10)

#### What was built

- **Packaging:** `gg-tracker-stats` and `gg-tracker-mcp` 0.1.0 have READMEs for PyPI,
  license files, `py.typed`, keywords, classifiers and project URLs. The MCP server
  requires `gg-tracker-stats>=0.1,<0.2`. Both console scripts have a `--version` flag.
- **`release.yml`:** tags trigger it, or it can be run by hand for TestPyPI. Its jobs:
  1. **build:** builds the package, checks the files and metadata, checks the tag
     version, and checks the target index.
  2. **publish:** waits for approval in a per-package, per-index environment, then
     publishes with trusted publishing and attestations.
  3. **smoke:** installs the new version in a fresh project and runs it.
- **Scripts:** `check_dist.py` (contents, metadata, tags, index preflight) and
  `smoke_release.py` (an isolated install from the target index), both unit-tested.
- **CI:** builds and checks both packages on every PR.
- **Docs:** ADR-0012, `docs/RELEASING.md`, and a root README section on using the server
  from Claude Code and Claude Desktop.

#### How Claude Code was used

- **Planned first.** The owner corrected the plan: a manual TestPyPI command using
  `--index-strategy first-index` would let any dependency come from TestPyPI. Instead,
  the workflow and the docs share one smoke script, which uses an explicit index for our
  two packages only.
- **Checked facts before relying on them.** The publish action's SHA came from the GitHub
  API, by resolving the annotated tag to its commit. A probe project showed how `uv.lock`
  records each index. The environments' branch policies were read through the API.
- **Tested the workflow's shell logic** with the six trigger cases, and audited the
  workflows with `zizmor --offline` (no findings).

#### What went wrong

1. **A wrong README example.** `load_matches` also needs the league and season. Running
   the example caught it.
2. **The sdist checks flagged directory entries** as unexpected files. The reader now
   lists files only.
3. **A replacement in `check_dist.py` silently missed,** because the format hook had
   already wrapped the line. The range test caught it.
4. **Pre-releases.** `0.1.0rc1` sorts below `0.1`, so a pre-release stats version can't
   satisfy the MCP package's range. The preflight check ignores pre-releases, and
   RELEASING.md uses `.postN` for repeat rehearsals.

#### The first release (2026-12-10)

- **TestPyPI rehearsal:** stats, then mcp, each run by hand (runs 48614437758 and
  48615992813). Build, publish and smoke all passed. The smoke job took only our two
  packages from TestPyPI and everything else from PyPI.
- **PyPI:** the owner pushed `gg-tracker-stats-v0.1.0` and approved `pypi-stats` (run
  48663162821), then pushed `gg-tracker-mcp-v0.1.0` and approved `pypi-mcp` (run
  48663665624) once the stats run had finished. The mcp preflight found stats 0.1.0 on
  PyPI. Both smoke jobs passed, and
  `uvx gg-tracker-mcp --version` prints `gg-tracker-mcp 0.1.0`.
- **What went wrong:** the first tag attempt pasted three lines with a `!` prefix on
  each into one prompt. Only the first line ran, and bash read `!git` as a missing
  command, so no tag was created. Claude checked `git ls-remote` and PyPI rather than
  assuming the release had started, and the tag went out as a single line.

#### My notes

<!-- Your own reflections on step 4.3. -->


## Stage 5: Weekly report agent

### Step 5.1: the weekly report agent, part 1: facts, skill, check, workflow (2026-12-11)

#### What was built

- **Facts:** `scripts/weekly_facts.py` reads two snapshots from the `data` branch's git
  history (the latest, and the newest one at least six days older) and writes
  `facts.json`. It covers new results, runs started or extended, droughts, and league
  changes. Golden tests build the "week-earlier" snapshot from the committed CSVs, cut
  at 2026-11-26, and commit both snapshots to a throwaway git repo with fixed dates.
- **Skill:** `.claude/skills/weekly-report/SKILL.md`, which sets the format and the
  descriptive-only rules.
- **Grounding check:** `scripts/report_grounding.py` checks the report's numbers, bold
  team names, headings, links, wording and format.
- **Workflow:** `weekly-report.yml` has three jobs:
  1. `write`: the AI job, read-only.
  2. `propose`: no AI; runs the check and opens the PR.
  3. `issue`: opens or closes the failure issue.

  `scripts/agent_run.py` logs turns, tokens and duration, and fails the job if a tool
  outside the allowlist ran. `pipeline_issue.py` gained `--kind weekly-report`.
- **Docs:** ADR-0013, a SECURITY.md section on the agent, and the ROADMAP.

#### How Claude Code was used

- **Planned first, from evidence.** Before the plan, Claude read the `data` branch's
  history and found it only starts on 2026-12-09, which is why the fallback exists.
  It read the action's docs at the pinned commit and found two things:
  - the default GitHub App path needs `id-token: write` and can write, so the job
    passes its own read-only token instead;
  - the default "auto" permission mode reviews unlisted calls rather than denying them,
    so the job uses `dontAsk`.

  It also read the action's source to confirm that `--max-turns`,
  `--setting-sources` and the execution-file format work as the workflow expects.
- **Ran the facts script on the real data** (a local clone of the `data` branch)
  before writing tests. The first data commits have no `matches/` files, which led to
  the date-based fallback.
- **Wrote the check's tests as mutations of one good report:** each case breaks one
  rule and expects exactly that problem to be reported.

#### What went wrong

1. **The fixture report passed for the wrong reason.** "51 new results" matched only
   because a GG % of 50.8 rounds to 51. Facts now include the week's total, so the
   headline's number really comes from the data.
2. **The same tolerance makes small numbers weak.** A test using 99 as the "wrong"
   number passed, because some decimal in the data rounds to 99. That limit is now
   written down in the check's docstring and the ADR. The owner's review covers it.
3. **The first commits had no matches files,** so `git show` failed on the oldest
   snapshot. The facts now fall back to dates for those.
4. **GitHub Actions may not open PRs in this repo** (`can_approve_pull_request_reviews`
   is off). The propose job pushes the branch and prints a compare link if PR creation
   is refused.

### Step 5.1, part 2: the reports page (2026-12-11)

#### What was built

- **`#/reports`** lists the weekly reports, and **`#/reports/<year>-W<week>`** shows one.
  There's a "Weekly reports" link in the header.
- **Bundled at build time.** Vite bundles `reports/*.md` with `import.meta.glob`, each
  report as its own lazy chunk. That means no index file and no extra staging step. A
  merged report redeploys Pages through a `reports/**` path filter.
- **Rendered safely.** **react-markdown** (new dependency, approved) runs in a lazy
  chunk with `skipHtml`, an element allowlist and http(s)-only links. Links into the
  site become in-app links.
- **Fixture report outside production.** Development, the tests and the e2e build
  (`--mode e2e`) also list the grounding check's fixture report as 2026-W50, so the
  pages can be seen and tested before the first real report. The production build
  doesn't contain it; this was checked in `dist/`.

#### What went wrong

1. **Over the bundle budget.** react-markdown and micromark add about 36 KB gzipped
   (119 KB raw) in a lazy chunk that only report pages load. The entry chunk didn't
   change. The total-JS budget went from 280 to 305 KB, because the growth is
   lazy-loaded and limited to the new page.
2. **A flaky test that was already there showed up.** A findings-page test waited for
   one lazy chart and then counted all five. With more test files running at once, it
   failed once. It now waits for all five.

### Step 5.1, part 3: the dry runs (2026-12-11)

Three `workflow_dispatch` dry runs on Haiku took 4 to 6 turns and about 14 s each,
with roughly 53k input and 3k output tokens. The MCP server was connected each time,
and only the allowed tools ran. Each run taught something:

1. **Run 48680274453: the check caught the agent.** The draft said "no runs or
   droughts changed" without the findings link. The skill now says that any mention of
   runs needs the link, and that runs which didn't change are best left out (#30).
2. **Run 48681666357: the check passed, but the facts were wrong.** La Liga's GG % moved
   while the facts said there were 0 new results. football-data.co.uk had added a
   result dated 2026-10-10 (Vallecano 0-5 Ath Bilbao) between the snapshots. The oldest
   snapshot has no matches files, and the date cut-off missed it. New results now come
   from each team's change in matches played, checked against the league total (#31).
   The lesson: a report can pass the grounding check and still be incomplete. The check
   confirms that what's written is in the data, not that everything in the data is in
   the report. Reading the draft is what caught this.
3. **Run 48683226280: the draft was right, the check too strict.** It wrote "over 2.5
   goals 48.6%", and 2.5 there names the measure rather than giving a figure. "Over 2.5"
   and "under 2.5" are now treated as labels; a bare 2.5 is still checked.
4. **Run 48684379889: the first real report.** It opened #33 with
   `reports/2026-W50.md`, and the `web` and `e2e` checks failed on it. The cause was
   in the reports page (#28), not the report. Outside production the site lists the
   fixture report as 2026-W50, and the published reports were spread over it, so the
   real 2026-W50 replaced the fixture that the tests expect. Any real report would
   have collided sooner or later. Now tests and the e2e build see only the fixture,
   the dev server shows both, and production shows published reports only (#34).
   After `main` was merged into #33 (through the REST API, since this `gh` has no
   `pr update-branch`), its checks passed. Merging it redeployed Pages, and the
   report went live. The lesson: test fixtures shouldn't share a key with real data
   that will arrive later.

#### My notes

<!-- Your own reflections on step 5.1. -->


### Step 5.2: the @claude PR assistant (2026-12-11)

#### What was built

- **`claude.yml`.** The owner mentions `@claude` in an issue, a PR comment, a review
  comment or a review. It has two jobs:
  - a `gate` job with no secrets, whose job-level `if:` accepts only PsyrrasG, the
    phrase and this repository, followed by `scripts/claude_gate.py`, which looks up
    where an `issue_comment` PR comes from;
  - the `claude` job, which runs claude-code-action with the job's own token, a short
    Bash allowlist, no web, and the repo's local Claude settings kept out.
- **CI by hand:** `ci.yml` gained `workflow_dispatch`, because the assistant's commits
  don't start CI.
- **Tests:** sample events for the owner, strangers, bots, look-alike logins and forks,
  checked against the gate script and against the workflow's real `if:` conditions
  through a small evaluator for GitHub expressions.
- **Docs:** ADR-0014, SECURITY.md, CLAUDE.md and the ROADMAP.

#### How Claude Code was used

- **Read the docs and the source.** The docs say to install the Claude App and grant
  `id-token: write`. The action's source at the pinned commit (`src/github/token.ts`,
  `src/modes/tag/index.ts`) showed three things:
  - `github_token` skips the App-token exchange;
  - tag mode adds `--permission-mode auto` *before* the workflow's arguments, so our
    `acceptEdits` wins;
  - its push wrapper only updates the session's branch.
- **Asked the owner to decide on the App.** It was a trade-off: no third-party write
  access, against CI not starting by itself on the assistant's commits. The owner chose
  `GITHUB_TOKEN`, and Sonnet as the default model.
- **Found the gap in the obvious design.** An `issue_comment` payload doesn't say
  whether a PR comes from a fork, and that event runs with secrets. A job-level `if:`
  alone can't refuse forks there, hence the gate job.
- **Mutation-tested the tests.** Claude removed the owner check, then the fork check,
  from the workflow's `if:` and confirmed that the tests failed.

#### What went wrong

1. **The first fork mutation went unnoticed.** With the review events' fork check
   removed, the tests still passed: the gate script refused those events anyway. That
   was defense in depth working, but the spec asked for the job-level `if:` to stop
   them before a runner starts. A test now asserts exactly that.
2. **A test matched a comment.** "No `id-token` anywhere" found the words in the
   workflow's header comment. It now checks the parsed permissions instead.
3. **zizmor flags `issue_comment` as a dangerous trigger.** That's right in general,
   and this repo uses it on purpose. The finding is suppressed on that line, with a
   pointer to the gate and ADR-0014.

#### My notes

<!-- Your own reflections on step 5.2. -->


## Stage 7: Polish

### Step 7.1: presentation (2026-12-11)

#### What was built

- **Screenshots** (`docs/images/`): the league overview with the matchday chart (the
  README's hero), the team table at 1280 px and 390 px, a team page, the findings page
  and the 2026-W50 report. They were taken from a production build (`pnpm build`) with
  the live `data` branch staged by `scripts/stage_site_data.py`, as the Pages deploy
  does, and served by `vite preview`. Live data rather than the golden fixtures, because
  the production build bundles only published reports and the figures then match the
  live site. Compressed with pngquant.
- **README** rewritten as a landing page: badges, the headline finding, features, an
  architecture diagram that now includes the weekly report path, how the project was
  built with Claude Code (with a placeholder for the owner's own words), the MCP
  install, running it locally, the stack, credit and the responsible-gambling note.
- **SECURITY.md** reviewed as a whole and regrouped: secrets and code, workflows
  (including the release path), input data, the MCP server, and Claude Code locally
  and in CI.
- **Repository metadata** (description, homepage, topics) and **GitHub Releases** for
  the two 0.1.0 tags, with notes the owner approved first.
- **ROADMAP:** Stage 7 done; the demo GIF moved to "Later / ideas"; the first live
  `@claude` test recorded as pending.

#### How Claude Code was used

- **The Playwright MCP took the screenshots.** Its origin allowlist already included the
  preview port (4173). It may write files only inside the repository, so the raw shots
  went to the gitignored `.playwright-mcp/`.
- **A docs pass with a narrow brief.** Claude checked every relative link in the docs
  (none broken), the ADR statuses (all Accepted) and "planned / in progress" notes. Past
  dev-log entries and the owner's notes were left as written.
- **Claims checked against the workflows.** Before writing SECURITY.md, Claude read
  each workflow's permissions and the repository's environments. Two old statements
  were wrong: three workflows use `permissions: {}` rather than `contents: read`, and
  input validation was still labelled *planned*. The data publish job also keeps its
  checkout's credentials on purpose, so "checkouts don't keep credentials" now names
  that exception.

#### What went wrong

1. **Scrolled screenshots.** The page kept its scroll position between shots, and
   pressing Home scrolled the table instead of the page. Clicking each page's heading
   scrolled it into view (`browser_evaluate` is denied, on purpose).
2. **The findings charts were cut off** at 800 px; that shot uses a 1080 px viewport.

#### My notes

<!-- Your own reflections on Stage 7. -->


## Stage 8: Upcoming fixtures

### Step 8.1: fixtures data (2026-12-19)

#### What was built

- **`gg-tracker fixtures`** writes `fixtures.json`, the upcoming fixtures of the current
  window for E0, SP1, I1 and D1, from football-data.org's free v4 API
  ([ADR-0015](adr/0015-upcoming-fixtures.md)). The file is new and additive, with
  `schema_version` 1, its own schema, and generated TypeScript types.
- **Windows in London time:** weekend Fri 00:00 to Tue 00:00, midweek Tue 00:00 to
  Fri 00:00, half-open, stored in UTC. `--window` and `--now` override the defaults.
  Hypothesis checks the tiling, the boundaries and every clock change from 2020 to 2040.
- **Provider design:** a `FixtureProvider` protocol, a `competitions.json` config (our
  code to provider code and kind), and a committed id-keyed team mapping. An unmapped
  team fails with one message that lists them all.
- **Statuses:** `TIMED` and `SCHEDULED` are kept as `scheduled` (with
  `time_confirmed`), `POSTPONED` is kept as `postponed`, and cancelled, awarded or
  already-started matches are dropped. An unknown status fails.
- **`tzdata`** became a runtime dependency, so Europe/London resolves everywhere.

#### How Claude Code was used

- **Plan first, docs before code.** The plan was approved before any code. Claude read
  the API's docs (through the web-fetch agent) instead of guessing. That surfaced three
  things: the docs contradict themselves on whether `dateTo` is inclusive (so we ask for
  a wider range and filter ourselves), the rate-limit headers are `X-RequestsAvailable`
  and `X-RequestCounter-Reset`, and no attribution is required (we credit anyway).
- **The token never entered the session.** The owner didn't want the token in Claude's
  environment. Claude wrote a stdlib-only script to list team ids and names, and the
  owner reviewed it and ran it in their own terminal. Claude then read only the output
  file and built the 78-team mapping from it, checked against the golden season's names
  and slugs.
- **A leak path closed on the way.** Typer's pretty tracebacks can print local variables.
  This version defaults that off, but the CLI now sets it explicitly and a test pins it,
  so a later upgrade can't expose the token.

#### What went wrong

1. **A planned change wasn't needed.** The plan said `publish_data.py validate` would
   crash on `fixtures.json` in `site-data/`. On reading the code, `data_files` only
   collects the files it knows, so the script was left alone. The pipeline step will add
   the file on purpose.
2. **A folder and a module clashed.** The mapping folder `teams/` would have sat next to
   `teams.py`. It was renamed `team_maps/` before anything imported it.
3. **The release check rejected the package data.** `check_dist.py` bans `.json` in the
   wheel, to keep data files out of PyPI. Building the wheel locally caught it before CI
   did. The stats package now lists its two config files by exact path, a test ties that
   list to the files on disk, and every other `.json` is still refused.
4. **A golden-file helper used `hash()`**, which changes between runs for strings. It
   didn't affect the output (the parser ignores match ids), but it was replaced with a
   constant.

#### My notes

<!-- Your own reflections on step 8.1. -->

### Step 8.2: the Fixtures page (2026-12-19)

#### What was built

- **`#/fixtures/:code`**, a new nav item. It loads the index, the league file and
  `fixtures.json` in parallel and joins each team by slug. A team missing from the league
  file shows "–" for its side and has no link, instead of failing the page.
- **A mirrored row.** From 1280 px each fixture is one table row: `Pos | M | Overall |
  Home | kick-off and teams | Away | Overall | M | Pos`. Last 5 reads oldest to newest on
  the left and newest to oldest on the right, so the newest result is always next to the
  fixture; each chip list's label says which order it uses. Pos is a "–" placeholder.
- **Local time.** Dates and kick-offs are shown in the visitor's time zone, which the page
  names; the window itself is described in London time, as the file defines it. Fixtures
  that kicked off more than 3 h ago are hidden.
- **Cards below 1280 px**, built from the same cell list as the table, so the two
  layouts can't disagree.
- **States:** an unpublished `fixtures.json` (404, as on the live site until step 8.3)
  says "No fixtures published yet"; an empty league names the window and its dates.
- **Per-route meta descriptions** through `PageTitle`, and the football-data.org credit
  in the footer.

#### How Claude Code was used

- **One function for the mirror.** `sideCells(team, side)` returns a side's cells in
  display order; the table, the cards and the unit tests all use it, so the mirror rule
  is tested once instead of in three places.
- **Looking before committing.** The Playwright MCP showed the first version overflowing
  by about 120 px at 1280: the chips and run pills were the wide parts. They gained a
  `compact` size used only on this page, and an e2e test now measures the overflow.
- **A fixed clock for the e2e tests and the screenshot.** The golden fixtures are dated
  December 2026, so the e2e tests pin the browser clock and time zone. The MCP can't set
  the clock (its evaluate tool is denied), so the README screenshot came from a
  throwaway Playwright script against the e2e build.

#### What went wrong

1. **A commit went in with a failing test.** The commit was chained after a `grep` of
   the test output, so it ran even though one test failed. The failure was flaky and
   load-dependent: with the new test file in the parallel run, the league page's first
   `findBy` sometimes passed Testing Library's 1 s default, and the meta description was
   set a frame after the page. A follow-up commit switches `PageTitle` to a layout effect
   and raises the async timeout to 5 s; eight full runs in a row then passed.
2. **Wrong expectations in my own tests**, twice: a Tokyo grouping case, and Man City's
   overall Last 5, which reads the same both ways, so "reversed" looked unchanged.
3. **A `<dl>` holding headings** would have failed axe; the cards use one `dl` per group.

#### My notes

<!-- Your own reflections on step 8.2. -->

### Step 8.3: the fixtures pipeline (2026-12-19)

#### What was built

- **`update-fixtures.yml`**, Tuesday and Friday at 07:47 UTC, publishes the starting
  window's `fixtures.json` to the `data` branch. The football-data.org token is a
  repository secret, visible to one step. The workflow publishes only on a real change,
  redeploys the site, and has its own `fixtures-pipeline` failure issue.
- **Results moved to the end of each window:** `update-data.yml` now runs Tuesday and
  Friday at 06:17 UTC; the Monday run is gone.
- **A completeness check** (`scripts/check_results_complete.py`): before publishing
  results, every fixture of the window that just ended must have a result in the new
  build. If one is missing, nothing is published, and the run lists the missing
  matches. A manual `skip_completeness` covers a match postponed after the fixtures
  were published.
- **Two writers, one branch:** a shared `data-branch` concurrency group, and syncs that
  each touch only their own files. `stage_site_data.py` now stages `fixtures.json`, so
  e2e uses the real path.

#### How Claude Code was used

- **Reading before planning paid off twice.**
  - `publish_data.py sync` only replaces the files it knows, so the results publish
    already kept `fixtures.json`. The plan pinned that with a test instead of changing
    code, and recorded why `fixtures.json` must never join that list.
  - `pipeline_issue.py` closes its issue on any success. That decided the
    two-workflow design: in one workflow, the 07:47 fixtures success would have closed
    the issue a 06:17 completeness failure had just opened.
- **An assumption corrected while coding.** The plan matched a fixture to a result by
  home and away team alone, on the grounds that a pair meets once per league season.
  Writing the tests showed that this is only safe with the date: the check now also
  requires a London date inside the window.
- **Workflow tests on the YAML itself** pin the schedules, the shared concurrency
  group, the permissions, the pinned SHAs, the step order, and that the token appears
  exactly once, in one step's `env`. actionlint (through `uvx`) is clean.

#### What went wrong

1. **The same chaining slip as in 8.2.** A commit ran after `ruff check … | tail -1`.
   `tail` exits 0, so a lint error didn't stop it. The commit was local and was amended
   at once; checks now run with `set -o pipefail`.
2. **A summer-time bug caught in review of my own code.** The fixtures commit message
   first took the window's dates from the UTC timestamps, which in summer start at
   23:00 the day before. It now moves 12 hours inside each bound before taking the date,
   and a test covers a BST window.
3. **The format hook removed imports** from a test file written in two steps (helpers
   first, so the imports were unused for a moment). A rerun showed `NameError`
   straight away.

#### My notes

<!-- Your own reflections on step 8.3. -->

#### Follow-up: publishing the first window mid-weekend (2026-12-20)

The first `fixtures.json` was due on Tuesday, so that weekend would never have been
checked. Asked whether `--now 2026-12-18T00:00:00Z` would give the whole weekend, Claude
read the code first and answered no: the provider dropped matches by the API's status
*today* (finished, in play), before `--now` was looked at, and `generated_at` would have
claimed 18 December. The fix keeps started matches and lets `build`'s existing
kick-off filter decide against `now`, so a normal run is unchanged. `generated_at` now
always comes from the clock, and `update-fixtures.yml` takes an optional `now` input for
manual runs, passed through `env` only. Tests pin both, and the golden file didn't move.

### Step 8.4: site polish (2026-12-20)

#### What was built

Web only, in three rounds of review on one branch.

1. **Round 1:**
   - league flag icons: inline SVG, `aria-hidden`, one mapping with a `kind`, so a cup
     can use a trophy later;
   - "New ← Old" or "Old → New" under each Last 5 header;
   - NG chips in soft rose;
   - column and header lines in every table;
   - left-aligned tables.
2. **Round 2:**
   - the fixtures table is centred, with larger text, and the kick-off time moves into
     a tooltip that opens on hover, focus and tap and closes on Escape (WCAG 1.4.13);
   - "Overall", "Home" and "Away" group headers;
   - Title Case everywhere, with the CSS `uppercase` removed;
   - a new site header.
3. **Round 3:**
   - a small "without" above "Scoring" and "Conceding";
   - the fixtures table loses its date rows and Pos columns, reads "Matches", and keeps
     every row one line high.

#### How Claude Code was used

- **Options before building.** The header was prototyped three ways behind a temporary
  `?nav=` switch, never committed. Each was screenshotted at 1280 and 390 px, in light
  and dark, and the owner picked A (underline tabs).
- **Before and after screenshots** came from throwaway Playwright scripts with the
  clock pinned to the golden fixtures' weekend (the Playwright MCP can't pin the clock
  or emulate dark mode). Looking at the after shots caught a missed label ("League
  overview").
- **Measuring instead of guessing.** A script read the fixtures table's min-content
  width at 1280 px after each change. When names on one line made it about 130 px too
  wide, Claude stopped and asked rather than shrinking text further. The owner chose
  sideways scrolling, and the fit test became a no-page-overflow test.
- **README images** were taken, as in Stage 7, from a production build serving the
  live `data` branch (staged by `stage_site_data.py`), then compressed with pngquant.
  The fixtures image uses this morning's clock, so it shows what the live site shows.

#### What went wrong

1. **The fixtures table overflowed 1280 px** twice: by 12 px after the column lines,
   and by 66 px after the larger fonts. Tighter cell padding fixed both, until round 3
   gave up the fit on purpose.
2. **Screen-reader text made the page 861 px wide.** An `sr-only` span is absolutely
   positioned, so with no positioned ancestor it escaped the table's scroll box. The
   scroll boxes are now `relative`, and an e2e test checks that the page never scrolls
   sideways.
3. **A stale `dist-e2e`** made one check look as if that fix had failed. Rebuilding
   settled it.
4. **The CSS went over budget** (6.4 kB against 6). The header's blur and gradient, the
   tooltip's shadow and transform, and the word "blur" in a code comment, which
   Tailwind's scanner turned into a class, added about 1.3 kB over `main`. Plainer
   styles brought it to 5.4 kB without raising the budget.
5. **A bulk test rename went too far.** It changed screen-reader summary sentences that
   should stay sentence case, and those changes were reverted.
6. **Brief flakiness:** two dark-mode e2e tests and five Vitest tests timed out once
   each under load, then passed on several reruns.

#### Decisions

- **Last 5 order:** the league tables keep newest first, labelled "New ← Old".
- **Dark mode:** the pages stay light; only the header follows the system theme.
- **Labels:** the nav link reads "Findings"; header option A; a lowercase "without".
- **Fixtures width:** the table may scroll sideways at 1280 px, so team names stay on
  one line.

#### My notes

<!-- Your own reflections on step 8.4. -->

### Step 8.6: points and results in the league tables (2026-12-20)

#### What was built

- **Data:** `wins`, `draws`, `losses`, `points` and `goal_difference` in each team's all,
  home and away figures. They are optional in the contract (`null` by default), because the
  schema guard counts a new required field as breaking. The exporter always fills them.
  The MCP server didn't change.
- **Table:** a P column, then Overall, Home and Away, each split into Results (M, W, D, L)
  and Goals, under three header rows. The default order is points, goal difference, goals
  for, name.
- **Group switch:** All Groups, Overall, Home or Away, kept in the URL as `?view=`.

#### How Claude Code was used

- **Measuring before planning.** The brief asked for a table that fits 1280 px. Claude
  measured the existing one while still planning: about 2,620 px in a 1,248 px box. It gave
  options instead of shrinking fonts. The owner kept sideways scrolling and asked for a
  switch to one group as well. One group fits at 1280 px, and an e2e test checks it for all
  four leagues.
- **An independent check of the figures.** Points, wins and goal difference in the new
  golden files were recomputed from the CSVs' own full-time result column for all 78 teams,
  with no mismatch.
- **Headers for screen readers.** `scope` alone is unreliable with two group levels, so
  each cell also lists its team, group, sub-group and column headers by id. A unit test
  resolves those ids.

#### What went wrong

1. **axe rejected "Sort by Points" on a button showing "P".** The unit test missed it,
   because "points" contains the letter "p". The button is now "Sort by P: Points", and the
   test compares whole words.
2. **The switch first hid only the headers.** The rows still rendered every cell; the new
   view tests caught it.
3. **The weekly facts golden file changed** too, though only in its two commit ids: they are
   hashes of a test repository built from the league files.

#### Decisions

- **Team A→Z now needs `?sort=team&dir=asc`**, since no parameters means points.
- **The "Sorted by points…" sentence** shows only while that is the order.
- **Data without the new fields** shows "–", keeps A→Z and drops the note, so the site works
  between the merge and the next data run.

#### My notes

<!-- Your own reflections on step 8.6. -->

### Step 8.7: blue matchday bars and the fixtures match cell (2026-12-20)

#### What was built

- **Matchday chart:** blue bars (`sky-600`) with the same hatching for incomplete
  matchdays. The dashed season line is darker, because it crosses the bars.
- **Fixtures match cell:** home name, "vs" and away name in a fixed-width, three-part grid,
  so every "vs" lines up. Names are 13 px, without an underline; hover and focus change the
  colours, and the focus ring stays. The tooltip now starts with both full names, and
  "Postponed" sits under "vs". The phone cards didn't change.

#### How Claude Code was used

- **Checking the brief against git.** It asked for the blue used "before Stage 8". The
  history and an old README screenshot showed that the bars had always been green, so Claude
  said so in the plan and proposed the site's accent blue instead.
- **Calculating contrast,** which axe doesn't check for chart fills: the old green was
  2.5:1 on white, below the 3:1 that graphics need; the new blue is 4:1.
- **An e2e test for the alignment** compares the centre of every "vs", with a very long team
  name injected and a postponed fixture in the list.

#### What went wrong

1. **The tooltip was off centre.** Once its text was wider than the cell, it hung off to
   the right. A screenshot showed it; the tests didn't.

#### Decisions

- **The fixtures table still scrolls** in its own box at 1280 px, as decided in 8.4. Fitting
  it would leave about 123 px for both names.
- **The findings charts stay green.**

#### My notes

<!-- Your own reflections on step 8.7. -->

### Step 8.8: navigation and report cards (2026-12-20)

#### What was built

- **Navigation:** League Tables, Fixtures, Weekly Reports, Findings. The URLs are the same.
  League pages are headed "Premier League Table", and the findings page's title is
  "Findings".
- **Report cards:** each `##` section of a weekly report is a card with the league's flag,
  two to a row from 1024 px. The headline stays above the cards and the
  responsible-gambling note below them.

#### How Claude Code was used

- **Grouping the parsed report, not the text.** A small rehype plugin wraps the sections
  after the Markdown is parsed, so the reports, the skill and the grounding check stay as
  they were. The wrapper elements can't come from a report, because raw HTML is dropped; a
  test checks that.
- **The closing note** has no heading, so in Markdown it belongs to the last league. The
  plugin recognises it by its BeGambleAware link, or by being entirely in italics.
- **Flags are decoration.** They need the league names in `index.json`; if that can't be
  loaded, the report still shows, without flags.

#### What went wrong

1. **The work stopped halfway,** with the tests written but never run. On resuming, Claude
   read the whole uncommitted diff against the approved plan before running anything.

#### Decisions

- **Phones:** the longer label pushes part of "Findings" off a 390 px screen. The strip
  scrolls, the page doesn't.
- **Link previews are unchanged.** They are static and describe the whole site, since every
  route shares one URL (ADR-0007).

#### My notes

<!-- Your own reflections on step 8.8. -->

---

*Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. gg-tracker shows descriptive statistics, not betting advice. If you bet,
only stake what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).*
