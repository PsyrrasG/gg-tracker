# ADR-0014: The @claude PR assistant

- **Status:** Accepted
- **Date:** 2026-12-11

> Related: [ADR-0013](0013-weekly-report-agent.md) (the weekly report agent, the same
> action without write access). Workflow: `.github/workflows/claude.yml`.

## Context

The owner wants to ask Claude Code for help from GitHub itself. Mentioning `@claude` in
an issue, a PR comment or a review should get it to answer, fix something or add a test
on a branch. claude-code-action does this ("tag mode"), using the owner's Claude Pro
subscription (`CLAUDE_CODE_OAUTH_TOKEN`).

The repository is **public**, and that changes the risks:

- **Anyone can comment.** If a comment from anyone could start a run, strangers could
  spend the owner's plan and steer an agent that holds a write token.
- **Anyone can open a fork PR.** Tools such as `pytest` run code from the checked-out
  branch. On a fork PR, that is a stranger's code, running next to secrets and a write
  token.
- **`issue_comment` is the dangerous trigger.** It always runs the default branch's
  workflow with secrets, even on a fork's PR. Its payload doesn't say where the PR's
  head is. (`pull_request_review*` events from forks get a read-only token and no
  secrets, and their payload includes the head repository.)
- **Cost.** Each run uses the owner's plan, so nothing should run unless asked.

## Decision

**1. Only the owner, only this repository, only when asked.** `claude.yml` listens for
new issue and PR comments, new review comments and submitted reviews. It has no
`pull_request` trigger, so nothing runs when a PR opens. Two jobs:

- **`gate`** (no secrets; `contents: read`, `pull-requests: read`).
  - Its job-level `if:` requires the comment or review author to be `PsyrrasG` and the
    text to contain `@claude`.
  - For review events it also requires the PR's head repository to be this repository.
  - Any other comment skips the run before a runner starts.
  - `scripts/claude_gate.py` then repeats the checks. For an `issue_comment` on a PR it
    looks up the head repository through the API. A fork, or a failed lookup, means no.
- **`claude`** runs only if the gate says yes.

The action's own fork check (`allow_fork_prs`, false by default) is a third layer.

**2. The job's own `GITHUB_TOKEN`, not the Claude GitHub App.** The docs' default
path installs the Claude App and grants `id-token: write`, so the action can exchange
an OIDC token for an App token. Passing `github_token` skips that exchange (checked in
the action's source at the pinned commit):

- **No third-party app holds write access to the repository.**
- **No `id-token`.**
- **The token expires when the job ends** and is limited to `contents`,
  `pull-requests` and `issues: write`.

The cost: commits pushed with `GITHUB_TOKEN` don't start workflows, so CI doesn't run
on the assistant's commits by itself. `ci.yml` gained `workflow_dispatch`
(`gh workflow run ci.yml --ref <branch>`); closing and reopening the PR also works.
Comments appear as `github-actions[bot]`.

**3. Tools are allowlisted.** The session runs with `--permission-mode acceptEdits`
(passed after the action's own `auto`, so it takes effect):

- **Edits:** only inside the workspace.
- **Bash:** only the listed commands. Anything else is denied, not sent to a safety
  review. The list is `uv run pytest`, `uv run ruff`, `uv run mypy`, `pnpm test`,
  `pnpm lint`, `pnpm typecheck`, `pnpm build`, `git status`, `git diff` and `git log`.
- **Git, from the action:** its add, commit, push and rm wrappers, where push can only
  update the session's own branch.
- **No web:** WebFetch and WebSearch are denied.
- **Limits:** `--max-turns 30`, a 25-minute step timeout and a 30-minute job timeout.

**4. The project's conventions, without its local permissions.** `--setting-sources
user` and `--strict-mcp-config` keep the repo's `.claude/settings.json` (its broader
allow rules such as `uv sync` and `git switch`, and its hooks) and `.mcp.json`
(Playwright, live-data MCP) out of CI. `--append-system-prompt-file CLAUDE.md` still
gives the session the project's rules: Conventional Commits, tests with every change,
never commit to `main`, the honesty principle.

**5. Model.** `claude-sonnet-5-5` by default, because the assistant edits code across
files. The repo variable `CLAUDE_PR_MODEL` changes it. The name is checked against a
strict pattern first.

**6. One run per issue or PR at a time** (a concurrency group per number, queued rather
than cancelled).

## Consequences

- **Who can run it.** A stranger's `@claude` costs nothing, apart from at most a
  skipped run.
  - On an issue or PR comment, the gate job starts, finds it isn't the owner and
    stops. It holds no secret and only read permissions.
  - On a fork's PR, nothing with the subscription token or a write token runs, even
    when the owner is the one asking.
- **Tests stand in for a live check:** the forbidden cases can't easily be tried on a
  live repository from one account. `scripts/tests/test_claude_workflow.py` evaluates
  the workflow's real `if:` expressions on sample events, using a small evaluator for
  GitHub's expression syntax (`gh_expr.py`). `test_claude_gate.py` tests the script.
  Both cover the owner, strangers, bots, look-alike logins and forks, for every event
  type. Removing the owner or fork check from the `if:` makes them fail.
- **What remains trusted:** the owner's own branches and the code on them. Allowing
  `pytest` means running that code in a job with a write token. That's acceptable
  because only the owner's same-repository branches get there.
- **CI on the assistant's commits is manual** (see decision 2).
- **Revisit** if a second maintainer joins (extend the owner check, not
  `allowed_non_write_users`), or when upgrading the action: re-check how tag mode
  builds its tools and permission mode.
