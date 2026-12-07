# Security Policy

## Supported versions

Only the latest code on `main` (and the most recent published release, once releases
exist) receives security fixes.

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Report privately through GitHub's
[private vulnerability reporting](https://github.com/PsyrrasG/gg-tracker/security/advisories/new):
go to the repository's **Security** tab and choose **Report a vulnerability**.

Include what you found, how to reproduce it and the impact you expect. This is a
personal portfolio project maintained on a best-effort basis. I aim to acknowledge
reports within a week and will keep you updated until the issue is resolved.

## Security design

- **Secrets handling:** secrets live only in GitHub Actions secrets. Nothing secret is
  committed, `.env*` files are gitignored, and Claude Code is denied read access to them.
- **Least-privilege workflows:** every workflow defaults to `permissions: contents: read`
  and widens permissions per job only when that job needs it. Checkout does not persist
  credentials.
- **Pinned actions:** every third-party GitHub Action is pinned to a full commit SHA with
  a version comment. Dependabot keeps the pins and Python dependencies up to date
  (`uv.lock` is committed and CI installs with `uv sync --locked`).
- **No dependency confusion:** every workspace package has a unique `gg-tracker-*` name
  that was checked as free on PyPI before it was created. Workspace packages always resolve
  from the local workspace, and Dependabot ignores them, so a public package with the same
  name can't replace them (see [ADR-0002](docs/adr/0002-rename-ggstats-to-gg-tracker-stats.md)).
- **Read-only MCP server and agents** *(planned)*: the MCP server exposes read-only tools
  over our public JSON only, with no writes, no shell and no network access beyond
  fetching that JSON. Any Claude Code Action job is owner-triggered and runs with minimal
  per-job permissions.
- **Claude Code guardrails:** `.claude/settings.json` deny rules block reading `.env*` and
  `~/.ssh`, force-push, pushing to `main`, `rm -rf` and piping curl/wget to a shell. The
  `guard_bash.py` PreToolUse hook enforces the same rules (plus `sudo`) and explains why a
  command was blocked. It parses quotes and heredocs, so quoted text isn't mistaken for a
  command, and it still inspects command substitutions, `bash -c` scripts and `eval`. The
  hooks have their own tests.
- **Validated input data** *(planned)*: CSV rows from football-data.co.uk are validated
  through Pydantic models at the boundary and fail loudly on schema drift.

## Responsible gambling

gg-tracker publishes descriptive football statistics, not betting advice. If you gamble,
only stake what you can afford to lose. For free, confidential support, visit
[BeGambleAware](https://www.begambleaware.org/).
