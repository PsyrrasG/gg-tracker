"""Dry checks of .github/workflows/claude.yml: its real `if:` conditions, evaluated on
sample events, and the permissions and tool limits it declares (ADR-0014)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from claude_events import CASES, REPO, Case
from claude_gate import OWNER, decide
from gh_expr import condition, evaluate

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "claude.yml"
TEXT = WORKFLOW.read_text(encoding="utf-8")
DOC: dict[Any, Any] = yaml.safe_load(TEXT)
JOBS: dict[str, dict[str, Any]] = DOC["jobs"]
ACTION = "anthropics/claude-code-action@d305b0f28abc435c6c13fb5a49abec683fbfc74f"
ALLOWED_BASH = [
    "Bash(uv run pytest:*)",
    "Bash(uv run ruff:*)",
    "Bash(uv run mypy:*)",
    "Bash(pnpm test)",
    "Bash(pnpm lint)",
    "Bash(pnpm typecheck)",
    "Bash(pnpm build)",
    "Bash(git status:*)",
    "Bash(git diff:*)",
    "Bash(git log:*)",
]


def _author(event: dict[str, object]) -> object:
    item = event.get("review") or event.get("comment")
    user = item.get("user") if isinstance(item, dict) else None
    return user.get("login") if isinstance(user, dict) else None


def _context(case: Case) -> dict[str, object]:
    return {"github": {"event_name": case.event_name, "event": case.event, "repository": REPO}}


def _runs(case: Case) -> tuple[bool, bool]:
    """(gate job runs, claude job runs) for this event, as GitHub would decide."""
    gate_runs = condition(JOBS["gate"]["if"], _context(case))
    allowed = gate_runs and decide(case.event_name, case.event, REPO, case.head_lookup).allowed
    outputs = {"allowed": "true" if allowed else "false"} if gate_runs else {}
    needs = {"needs": {"gate": {"outputs": outputs}}}
    return gate_runs, condition(JOBS["claude"]["if"], needs)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_only_the_owner_on_this_repository_starts_claude(case: Case) -> None:
    _, claude_runs = _runs(case)
    assert claude_runs is case.allowed


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_the_job_if_stops_everyone_else_before_a_runner_starts(case: Case) -> None:
    gate_runs, _ = _runs(case)
    author = _author(case.event)
    if author != OWNER:
        assert gate_runs is False
    # Review events carry the PR's head repository, so forks are refused here already.
    head = case.event.get("pull_request")
    if case.event_name.startswith("pull_request_review") and isinstance(head, dict):
        head_repo = (head.get("head") or {}).get("repo")
        if not isinstance(head_repo, dict) or head_repo.get("full_name") != REPO:
            assert gate_runs is False
    if case.allowed:
        assert gate_runs is True


def test_owner_is_the_same_in_the_workflow_and_the_script() -> None:
    assert JOBS["gate"]["if"].count(f"'{OWNER}'") == 3


def test_triggers_are_comments_and_reviews_only() -> None:
    on = DOC.get("on", DOC.get(True))  # PyYAML reads the key `on` as True
    assert on == {
        "issue_comment": {"types": ["created"]},
        "pull_request_review_comment": {"types": ["created"]},
        "pull_request_review": {"types": ["submitted"]},
    }


def test_permissions_are_minimal() -> None:
    assert DOC["permissions"] == {}
    assert JOBS["gate"]["permissions"] == {"contents": "read", "pull-requests": "read"}
    assert JOBS["claude"]["permissions"] == {
        "contents": "write",
        "pull-requests": "write",
        "issues": "write",
    }
    assert all("id-token" not in job.get("permissions", {}) for job in JOBS.values())


def test_only_the_claude_job_sees_the_secret() -> None:
    assert "secrets." not in yaml.safe_dump(JOBS["gate"])
    assert yaml.safe_dump(JOBS["claude"]).count("secrets.CLAUDE_CODE_OAUTH_TOKEN") == 1
    assert TEXT.count("secrets.") == 1


def _action() -> dict[str, Any]:
    steps: list[dict[str, Any]] = [
        s for s in JOBS["claude"]["steps"] if str(s.get("uses", "")).startswith("anthropics/")
    ]
    assert len(steps) == 1
    return steps[0]


def test_action_is_pinned_and_uses_the_job_token() -> None:
    step = _action()
    assert step["uses"] == ACTION
    assert step["with"]["github_token"] == "${{ github.token }}"


def test_tools_are_limited() -> None:
    args = _action()["with"]["claude_args"]
    allowed = re.search(r'--allowedTools "([^"]*)"', args)
    assert allowed is not None
    assert allowed.group(1).split(",") == ALLOWED_BASH
    assert "--disallowedTools WebFetch,WebSearch" in args
    for flag in (
        "--permission-mode acceptEdits",
        "--setting-sources user",
        "--strict-mcp-config",
        "--append-system-prompt-file CLAUDE.md",
        "--max-turns 30",
    ):
        assert flag in args


def test_concurrency_and_timeouts() -> None:
    claude = JOBS["claude"]
    assert claude["concurrency"]["cancel-in-progress"] is False
    assert claude["timeout-minutes"] == 30
    assert _action()["timeout-minutes"] == 25
    assert JOBS["gate"]["timeout-minutes"] == 5


# --- The evaluator itself ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("'a' == 'A'", True),
        ("contains('Hey @Claude', '@claude')", True),
        ("x.y == null", True),
        ("!(1 == 1) || 'b'", "b"),
        ("'' && 'x'", ""),
        ("true && (false || 'it''s')", "it's"),
    ],
)
def test_evaluator(expr: str, expected: object) -> None:
    assert evaluate(expr, {}) == expected
