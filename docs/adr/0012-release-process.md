# ADR-0012: Releasing gg-tracker-stats and gg-tracker-mcp to PyPI

- **Status:** Accepted
- **Date:** 2026-12-10

> Related: [ADR-0002](0002-rename-ggstats-to-gg-tracker-stats.md) (package names and
> dependency confusion), [ADR-0011](0011-mcp-server-design.md) (the MCP server).
> Steps: [RELEASING.md](../RELEASING.md).

## Context

Stage 4 ends with `uvx gg-tracker-mcp` working for anyone. That needs both packages on
PyPI, because the server imports the export models from `gg-tracker-stats`. A release is
the one place where this project writes to an outside service under its own name, so it
needs:

- **No long-lived secrets.** An API token in repository secrets could leak or be misused.
- **A human decision.** Nothing reaches PyPI without the owner's approval.
- **Provenance.** Users can check that a file was built from this repo.
- **No broken first impression.** A version can never be re-uploaded, so mistakes on
  PyPI are permanent.
- **Low cost.** Free GitHub Actions only, and no paid services.

## Decision

- **Tags trigger releases.** Each package is versioned and tagged on its own:
  `gg-tracker-stats-vX.Y.Z` and `gg-tracker-mcp-vX.Y.Z`. Pushing a tag publishes to PyPI.
  `workflow_dispatch` publishes to TestPyPI by default. It refuses real PyPI unless the
  run starts from that package's tag, so every PyPI release has a tag.
- **Trusted publishing (OIDC), with no tokens.** PyPI and TestPyPI each trust
  `release.yml` with four environments, one per package and index: `pypi-stats`,
  `pypi-mcp`, `testpypi-stats` and `testpypi-mcp`. The build job picks the environment.
  Each environment requires the owner's approval. Only the publish job gets
  `id-token: write`. Every other job is read-only, or has no permissions at all.
- **Attestations.** `pypa/gh-action-pypi-publish` is pinned by SHA and runs with
  `attestations: true`. PyPI then shows a signed statement that ties each file to this
  workflow run.
- **Check before uploading.** The build job runs `scripts/check_dist.py`, which checks:
  - the tag matches the version;
  - the wheel and sdist contain the package, `py.typed` and the license, and no tests,
    caches or data;
  - the metadata has the URLs, the license, Requires-Python and the MCP package's stats
    version range;
  - the README credits football-data.co.uk and links to BeGambleAware, with no relative
    links.

  It then checks the target index: the version must be new there, and the MCP package
  needs a matching stats release already published. CI runs the same build and checks on
  every PR.
- **Smoke-test after uploading.** `scripts/smoke_release.py` installs exactly the
  published version in a throwaway project, runs `--version` and imports the package. On
  TestPyPI, only our two packages come from an explicit TestPyPI index. Everything else
  comes from PyPI, and the run fails if `uv.lock` shows otherwise. This matters because
  anyone can upload look-alike packages to TestPyPI.
- **Rehearse on TestPyPI first, then stats before MCP.** `gg-tracker-mcp` requires
  `gg-tracker-stats>=0.1,<0.2`. In the repo, the uv workspace source still points at the
  local copy for development.

## Consequences

- **A release takes two approvals,** one per package, and a few minutes. Nothing
  publishes by accident, and there is no token to rotate.
- **A bad version can be yanked but never replaced.** The checks before upload and the
  TestPyPI rehearsal exist for this reason.
- **TestPyPI needs new version numbers too.** A second rehearsal of the same version
  needs a post-release version such as `0.1.0.post1`. RELEASING.md explains this.
- **The MCP package's range has to move with stats.** When `gg-tracker-stats` reaches
  0.2, `gg-tracker-mcp` needs a release with a wider range. The preflight check catches a
  missing stats release, but not this upgrade.
- **There is a fixed list.** Adding a third package means adding environments, trusted
  publishers and an entry in `check_dist.PACKAGES`.
