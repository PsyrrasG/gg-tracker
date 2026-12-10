# Releasing gg-tracker-stats and gg-tracker-mcp

How to publish the two Python packages to PyPI. The reasoning is in
[ADR-0012](adr/0012-release-process.md). The workflow is
[`.github/workflows/release.yml`](../.github/workflows/release.yml).

**The rules:**
- **Rehearse on TestPyPI first.**
- **Release gg-tracker-stats before gg-tracker-mcp.** The MCP server requires
  `gg-tracker-stats>=0.1,<0.2`, and the build job refuses to publish it until a matching
  stats release exists on the same index.
- **A version can be uploaded only once,** on PyPI and on TestPyPI alike. Deleting a
  release doesn't free its version number.
- **Every publish waits for your approval** in the GitHub environment
  (`pypi-stats`, `pypi-mcp`, `testpypi-stats` or `testpypi-mcp`).

## One-time setup (done)

- **Trusted publishers:** pending publishers on PyPI and TestPyPI for this repo,
  workflow `release.yml`, and environments `pypi-stats` / `pypi-mcp` (PyPI) and
  `testpypi-stats` / `testpypi-mcp` (TestPyPI).
- **GitHub environments:** the same four names, each with the owner as required reviewer.
- **Recommended, not yet set:** limit `pypi-stats` and `pypi-mcp` to tags (Settings,
  Environments, Deployment branches and tags: tag patterns `gg-tracker-stats-v*` and
  `gg-tracker-mcp-v*`). The workflow already refuses PyPI without a tag; this makes GitHub
  enforce it too. Leave the `testpypi-*` environments open, so rehearsals can run from a
  branch.

## 1. Rehearse on TestPyPI

From `main`, after the release PR is merged:

```sh
gh workflow run release.yml -f package=gg-tracker-stats -f testpypi=true
gh run watch          # approve "testpypi-stats" when asked (Actions tab, or gh run view --web)
```

When that run is green:

```sh
gh workflow run release.yml -f package=gg-tracker-mcp -f testpypi=true
gh run watch          # approve "testpypi-mcp"
```

Each run has three jobs:
1. **build:** builds the package, checks its files and metadata, and checks TestPyPI.
2. **publish:** uploads the files, after your approval.
3. **smoke:** installs the new version in a fresh project and runs `--version` and an
   import.

Check the pages on https://test.pypi.org/project/gg-tracker-stats/ and
https://test.pypi.org/project/gg-tracker-mcp/. The README should display properly, the
links should work, and each file should show its attestation.

**Trying it by hand (optional).** Use the smoke script, not a hand-written `uvx`
command. The script takes **only** our two packages from TestPyPI, through an explicit
index, and everything else from PyPI. It then checks `uv.lock` to confirm this.

```sh
uv run python scripts/smoke_release.py gg-tracker-mcp 0.1.0 --index testpypi
```

Don't use `--extra-index-url` with TestPyPI, and don't put TestPyPI first with
`--index-strategy first-index`. Either one would let any dependency come from TestPyPI,
where anyone can upload look-alike packages.

### If the rehearsal fails

- **Before the upload** (build job red, or approval not given): fix the problem in a PR,
  merge it, and run the workflow again. Nothing was published.
- **After the upload** (smoke job red): TestPyPI already has this version and won't take
  it again. Fix the problem in a PR. To rehearse again, set a post-release version such
  as `0.1.0.post1` in the package's `pyproject.toml` on a branch, then run the workflow on
  that branch (`gh workflow run release.yml --ref <branch> -f package=… -f testpypi=true`).
  Don't merge that version change. Real releases keep their own numbers, so `main` stays
  at 0.1.0.
- **Use `.postN`, not `rcN` or `.devN`.** Pre-releases sort *below* 0.1.0, so they don't
  satisfy the MCP package's `gg-tracker-stats>=0.1` range.

## 2. Release on PyPI

Release gg-tracker-stats first:

1. **Check that both names are still free on PyPI**, right before the first real
   release. Both commands should print 404:

   ```sh
   curl -s -o /dev/null -w "%{http_code}\n" https://pypi.org/pypi/gg-tracker-stats/json
   curl -s -o /dev/null -w "%{http_code}\n" https://pypi.org/pypi/gg-tracker-mcp/json
   ```

   If either prints 200, **stop**. Someone else has taken the name, and the pending
   publisher won't work. Pick a new name (ADR-0002) before going on.
2. **Make sure `main` is green** and that the versions in
   `packages/gg-tracker-stats/pyproject.toml` and `apps/mcp/pyproject.toml` are the ones
   you want to release.
3. **Tag and push gg-tracker-stats:**

   ```sh
   git switch main && git pull --ff-only
   git tag -a gg-tracker-stats-v0.1.0 -m "gg-tracker-stats 0.1.0"
   git push origin gg-tracker-stats-v0.1.0
   gh run watch          # approve "pypi-stats"
   ```

4. **Wait until the smoke job is green.** Then check
   https://pypi.org/project/gg-tracker-stats/.
5. **Tag and push gg-tracker-mcp:**

   ```sh
   git tag -a gg-tracker-mcp-v0.1.0 -m "gg-tracker-mcp 0.1.0"
   git push origin gg-tracker-mcp-v0.1.0
   gh run watch          # approve "pypi-mcp"
   ```

6. **Try it as a user would:**

   ```sh
   uvx gg-tracker-mcp --version          # gg-tracker-mcp 0.1.0
   claude mcp add gg-tracker -- uvx gg-tracker-mcp
   ```

If the build job finds a tag that doesn't match `pyproject.toml`, it stops before
anything is uploaded. Delete the tag (`git push origin :refs/tags/<tag>` and
`git tag -d <tag>`), fix the version in a PR, and tag again.

## Later releases

1. **Bump `version`** in the package's `pyproject.toml` in a PR. If `gg-tracker-stats`
   moves to a new minor version (0.2), widen `gg-tracker-mcp`'s range in the same PR and
   release both.
2. **After merging,** rehearse on TestPyPI if the packaging changed. Then tag
   `<package>-vX.Y.Z` as above.
3. **If a release turns out broken,** yank it on PyPI (the project's "Manage" page) and
   release a fixed version. A yanked version can never be replaced.

---

*gg-tracker shows descriptive statistics from
[football-data.co.uk](https://www.football-data.co.uk/), not betting advice. For help
with gambling, visit [BeGambleAware](https://www.begambleaware.org/).*
