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

*Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. gg-tracker shows descriptive statistics, not betting advice. If you bet,
only stake what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).*
