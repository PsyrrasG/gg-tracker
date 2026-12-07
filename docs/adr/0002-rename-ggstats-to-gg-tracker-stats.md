# ADR-0002: Rename `ggstats` to `gg-tracker-stats` (dependency-confusion guard)

- **Status:** Accepted
- **Date:** 2026-12-07

> ADR-0001 (monorepo and static architecture) is listed in the roadmap but not written
> yet. Its number stays reserved.

## Context

The stats engine was created as the uv workspace package `ggstats`, which depends on
nothing. On its first run, Dependabot's `uv` updater
([run 47864485341](https://github.com/PsyrrasG/gg-tracker/actions/runs/47864485341))
looked up `ggstats` on PyPI. It found an **unrelated project with the same name**
(`ggstats` 0.1.2, "A package for evaluating model performance metrics"), treated it as
an upgrade of our 0.1.0, and ran `uv lock --upgrade-package ggstats==0.1.2`. That
failed with `dependency_file_not_resolvable`. The error message mentioned Python 3.15,
which was a red herring.

This is the **dependency-confusion** pattern. A public index holds a package with the
same name as a local or private one, and any resolver that doesn't know about the
workspace installs the public package. In this case:

- We were safe this time. The root `pyproject.toml` pins `ggstats` to the workspace
  through `[tool.uv.sources]`, and CI installs with `uv sync --locked`, so uv never
  went to PyPI for it.
- That protection only holds inside uv and this workspace. A plain
  `pip install ggstats`, a copy-pasted requirement, a future tool or a contributor's
  environment would install a stranger's code. We do not control that code, and its
  owner can publish new versions at any time.
- We could also never publish our package to PyPI under that name, and the roadmap
  plans PyPI releases.

Nothing had been published yet and only a smoke test imported the package, so a rename
was cheap now and would only cost more later.

## Decision

Rename the package everywhere and keep no alias for the old name:

| What             | Old                            | New                                              |
|------------------|--------------------------------|--------------------------------------------------|
| Distribution     | `ggstats`                      | `gg-tracker-stats`                               |
| Import package   | `ggstats`                      | `gg_tracker_stats`                               |
| Folder           | `packages/ggstats/src/ggstats` | `packages/gg-tracker-stats/src/gg_tracker_stats` |
| CLI (planned)    | `ggstats fetch\|build\|backtest` | `gg-tracker fetch\|build\|backtest`            |
| Commit scope     | `feat(ggstats): …`             | `feat(stats): …`                                 |
| Release tags     | `ggstats-v…`                   | `gg-tracker-stats-v…`                            |

Conventions that follow from it:

1. **All workspace packages are named `gg-tracker-*`** (for example the future
   `gg-tracker-mcp`). Before creating one, check on PyPI that the name is free.
   `gg-tracker`, `gg-tracker-stats` and `gg-tracker-mcp` all returned 404 on
   2026-12-07.
2. **Dependabot ignores workspace members.** The `uv` entry in
   `.github/dependabot.yml` ignores `dependency-name: "gg-tracker*"`, so a public
   package can never be offered as an "update" to one of our own packages.
3. **Workspace members always resolve from the workspace** (`{ workspace = true }`
   sources), and CI installs only from the committed lockfile (`uv sync --locked`).

## Consequences

- The import name is longer (`gg_tracker_stats`), and this PR touches many files once.
- All `gg-tracker*` names are ours, so the rename removes the collision for future
  publishing.
- The `gg-tracker*` ignore pattern would also skip a third-party PyPI package whose
  name starts with `gg-tracker`. We don't depend on one. If that changes, replace the
  wildcard with an explicit list of member names.
- The names are only "checked free", not reserved. Someone could still register
  `gg-tracker-stats` on PyPI before we do. We should publish (or register) the
  packages early, at the first release, to claim the names.
- The dependency-confusion guard is listed in `SECURITY.md` under "Security design".
