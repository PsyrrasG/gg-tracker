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
- **Read-only MCP server:** the MCP server exposes read-only tools over our public JSON
  only, with no writes, no shell and no network access beyond fetching that JSON
  ([ADR-0011](docs/adr/0011-mcp-server-design.md)).
- **The weekly report agent can't write** (see below).
- **Claude Code guardrails:** `.claude/settings.json` deny rules block reading `.env*` and
  `~/.ssh`, force-push, pushing to `main`, `rm -rf` and piping curl/wget to a shell. The
  `guard_bash.py` PreToolUse hook enforces the same rules (plus `sudo`) and explains why a
  command was blocked. It parses quotes and heredocs, so quoted text isn't mistaken for a
  command, and it still inspects command substitutions, `bash -c` scripts and `eval`. The
  hooks have their own tests.
- **Validated input data** *(planned)*: CSV rows from football-data.co.uk are validated
  through Pydantic models at the boundary and fail loudly on schema drift.

## The weekly report agent

`weekly-report.yml` runs Claude Code each Tuesday to draft a weekly report
([ADR-0013](docs/adr/0013-weekly-report-agent.md)). It runs without anyone watching
and reads text that comes from outside sources (team names in football-data.co.uk's
CSVs), so it is built on the assumption that its input may contain a prompt injection.

- **The AI job can't write.** The `write` job, where Claude runs, has only
  `contents: read`. The action gets the job's own read-only `GITHUB_TOKEN`, not the
  Claude GitHub App token (which can write), and no `id-token`. The only secret it
  holds is `CLAUDE_CODE_OAUTH_TOKEN`.
- **Tools are allowlisted, not reviewed.** The session has only the `Read` and `Write`
  tools: no Bash, no web fetch or search, no Edit. Permission mode `dontAsk` denies
  anything not explicitly allowed. The allow rules cover:
  - the seven read-only gg-tracker MCP tools, which read the local `data`-branch
    checkout, so the server makes no network calls;
  - reading `facts.json` and the skill;
  - writing one file, `report-work/report.md`.
- **No in-repo config in CI.** `--setting-sources user` and `--strict-mcp-config`
  mean the repository's `.claude/settings.json`, hooks and `.mcp.json` aren't loaded
  by the CI session.
- **Bounded.** At most 12 turns, a 10-minute step timeout and a 15-minute job timeout.
- **Checked after the run.** `scripts/agent_run.py` reads the session transcript and
  fails the job if any tool outside the allowlist ran.
- **Writing is a separate job, without AI.** `propose` holds `contents: write` and
  `pull-requests: write`. It runs no model. It runs the grounding check
  (`scripts/report_grounding.py`): every number, team name and link must match the
  data, and predictive wording is rejected. Only then does it open a pull request from
  a `report/<week>` branch. It never pushes to `main`.
- **A person publishes.** A report reaches the site only when the owner merges its
  pull request.
- **Rendering.** The site renders reports (`#/reports`) with react-markdown: raw HTML
  is dropped, only a fixed set of elements is allowed (headings, paragraphs, lists,
  bold, links), and only http(s) links are kept.

## Responsible gambling

gg-tracker publishes descriptive football statistics, not betting advice. If you gamble,
only stake what you can afford to lose. For free, confidential support, visit
[BeGambleAware](https://www.begambleaware.org/).
