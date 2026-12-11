# Security Policy

## Supported versions

Security fixes go to `main` and to the latest release of each package on PyPI:
[`gg-tracker-stats`](https://pypi.org/project/gg-tracker-stats/) and
[`gg-tracker-mcp`](https://pypi.org/project/gg-tracker-mcp/). Older releases are not
patched.

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Report privately through GitHub's
[private vulnerability reporting](https://github.com/PsyrrasG/gg-tracker/security/advisories/new):
go to the repository's **Security** tab and choose **Report a vulnerability**.

Include what you found, how to reproduce it and the impact you expect. This is a
personal portfolio project maintained on a best-effort basis. I aim to acknowledge
reports within a week and will keep you updated until the issue is resolved.

## Security design

There is no backend and no database. The site is static, the data is public JSON, and
the only secrets are in GitHub Actions secrets.

### Secrets and code

- **Secrets** live only in GitHub Actions secrets, and each is used by the one job that
  needs it. Nothing secret is committed, and `.env*` files are gitignored. Claude Code
  is denied read access to `.env*` and `~/.ssh`.
- **`main` is protected:** changes go in by pull request, with passing CI and a squash
  merge. Nothing is ever force-pushed.
- **Dependencies:** every GitHub Action is pinned to a full commit SHA with a version
  comment. `uv.lock` and `pnpm-lock.yaml` are committed, and CI installs from them
  exactly. Dependabot keeps pins and dependencies current. pnpm asks before a
  dependency may run install scripts, and the answers are committed.
- **No dependency confusion:** every workspace package has a unique `gg-tracker-*` name,
  checked as free on PyPI before it was created. Workspace packages always resolve from
  the workspace ([ADR-0002](docs/adr/0002-rename-ggstats-to-gg-tracker-stats.md)).
- **CodeQL** scans the Python, TypeScript and workflow code.

### Workflows

- **Least privilege.** Each workflow's top-level permissions are `contents: read` or
  none, and each job adds only what it needs. Checkouts don't keep credentials,
  except the data branch checkout that pushes it (a job that uploads no artifacts).
- **Data pipeline.** Only the `publish` job of `update-data.yml` can write, and it
  pushes only to the `data` branch, after the JSON has been validated against the
  schemas. A failure opens an issue from a separate job, the only one with
  `issues: write`.
- **Releases** ([ADR-0012](docs/adr/0012-release-process.md)). Packages are published
  to PyPI with trusted publishing (OIDC): no PyPI token is stored. Each package has its
  own environment that accepts only its release tag and needs the owner's approval. The
  uploads carry build attestations, and a smoke test installs the published version
  afterwards.

### Input data

CSV rows from football-data.co.uk are validated through Pydantic models at the
boundary, and the build fails loudly on schema drift. The published JSON carries a
`schema_version`. The site and the MCP server check it and ignore unknown fields.

### The MCP server

[`gg-tracker-mcp`](apps/mcp/README.md) exposes read-only tools over the published JSON
only: no writes, no shell, and no network access beyond fetching that JSON
([ADR-0011](docs/adr/0011-mcp-server-design.md)).

### Claude Code, locally

`.claude/settings.json` allowlists routine commands. It denies reading `.env*` and
`~/.ssh`, force-pushing, pushing to `main`, `rm -rf` and piping curl or wget to a shell.
The `guard_bash.py` hook enforces the same rules (plus `sudo`) and explains why a
command was blocked. It understands quotes and heredocs, and still inspects command
substitutions, `bash -c` and `eval`. The hooks have their own tests. The Playwright MCP
may open only the local dev and preview servers.

### Claude Code in CI

Two workflows run Claude Code with the owner's subscription token. Both:

- use the job's own short-lived `GITHUB_TOKEN`, not the Claude GitHub App, and have no
  `id-token`;
- allowlist their tools in a permission mode that denies anything not listed, and have
  no web access;
- don't load the repository's `.claude/settings.json`, hooks or `.mcp.json`;
- are limited in turns and time.

**The weekly report agent** (`weekly-report.yml`,
[ADR-0013](docs/adr/0013-weekly-report-agent.md)) runs unattended and reads team
names from outside data, so it assumes its input may contain a prompt injection.

- The job where Claude runs has only `contents: read`. Its tools are the seven
  read-only gg-tracker MCP tools (over a local data checkout), reading its inputs, and
  writing one file, the draft. No Bash. At most 12 turns.
- `scripts/agent_run.py` reads the session transcript afterwards and fails the run if
  any tool outside the allowlist ran.
- A separate job without AI holds the write permissions. It runs the grounding check
  (`scripts/report_grounding.py`): every number, team name and link must match the
  data, and predictive wording is rejected. Only then does it open a pull request.
- A report reaches the site only when the owner merges it. The site renders reports
  without raw HTML, with a fixed set of elements and http(s) links only.

**The @claude assistant** (`claude.yml`,
[ADR-0014](docs/adr/0014-claude-pr-assistant.md)) acts on comments in a public
repository, so it must not run for anyone but the owner, or on anyone else's code.

- Only `PsyrrasG` can start it. Any other comment, including a bot's, is skipped
  before a runner starts. A gate job with no secrets and read-only permissions
  (`scripts/claude_gate.py`) repeats the check before the job with the token runs.
  Nothing runs when a pull request opens.
- Fork pull requests never run, even when the owner asks. The allowed tools (tests,
  builds) would run a stranger's code next to a write token. Comment events don't say
  where a pull request comes from, so the gate looks it up and refuses anything but
  this repository, including when the lookup fails.
- Its token has `contents`, `pull-requests` and `issues: write`. It may edit files in
  the checkout and run only `uv run pytest/ruff/mypy`, `pnpm test/lint/typecheck/build`
  and `git status/diff/log`. The action's git wrappers push only to the session's own
  branch. At most 30 turns and 30 minutes.
- `scripts/tests/test_claude_workflow.py` evaluates the workflow's real `if:`
  conditions on sample events (the owner, strangers, bots, look-alike logins and
  forks, for each event type).

## Responsible gambling

gg-tracker publishes descriptive football statistics, not betting advice. If you gamble,
only stake what you can afford to lose. For free, confidential support, visit
[BeGambleAware](https://www.begambleaware.org/).
