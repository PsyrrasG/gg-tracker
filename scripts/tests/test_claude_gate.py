"""Tests for scripts/claude_gate.py: only the owner, only this repository, only @claude."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from claude_events import ASK, CASES, FORK, OWNER, REPO, Case, issue_comment
from claude_gate import OWNER as GATE_OWNER
from claude_gate import GhError, decide, head_repository, main


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_decide(case: Case) -> None:
    decision = decide(case.event_name, case.event, REPO, case.head_lookup)
    assert decision.allowed is case.allowed, decision.reason


def test_fork_refusal_names_the_fork() -> None:
    event = issue_comment(OWNER, ASK, on_pr=True)
    decision = decide("issue_comment", event, REPO, FORK)
    assert decision.reason == f"the pull request comes from {FORK}, not {REPO}: forks never run"


def test_other_events_and_actions_are_ignored() -> None:
    assert not decide("pull_request", {"action": "opened"}, REPO, None).allowed
    edited = issue_comment(OWNER, ASK) | {"action": "edited"}
    assert not decide("issue_comment", edited, REPO, None).allowed


def test_owner_matches_the_test_events() -> None:
    assert GATE_OWNER == OWNER


class FakeGh:
    def __init__(self, answer: str | None) -> None:
        self.answer = answer
        self.calls: list[list[str]] = []

    def __call__(self, args: Sequence[str]) -> str:
        self.calls.append(list(args))
        if self.answer is None:
            raise GhError("HTTP 404")
        return self.answer + "\n"


@pytest.mark.parametrize(
    ("answer", "expected"), [(REPO, REPO), (FORK, FORK), ("null", None), (None, None)]
)
def test_head_repository(answer: str | None, expected: str | None) -> None:
    gh = FakeGh(answer)
    assert head_repository(gh, REPO, 7) == expected
    assert gh.calls == [["api", f"repos/{REPO}/pulls/7", "--jq", ".head.repo.full_name"]]


def _run(tmp_path: Path, event_name: str, event: dict[str, object], gh: FakeGh) -> tuple[str, str]:
    (tmp_path / "event.json").write_text(json.dumps(event), encoding="utf-8")
    env = {
        "GITHUB_EVENT_NAME": event_name,
        "GITHUB_REPOSITORY": REPO,
        "GITHUB_EVENT_PATH": str(tmp_path / "event.json"),
        "GITHUB_OUTPUT": str(tmp_path / "output"),
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
    }
    assert main(env, gh) == 0
    return (tmp_path / "output").read_text("utf-8"), (tmp_path / "summary").read_text("utf-8")


def test_main_looks_up_the_head_of_an_issue_comment_pr(tmp_path: Path) -> None:
    gh = FakeGh(FORK)
    output, summary = _run(tmp_path, "issue_comment", issue_comment(OWNER, ASK, on_pr=True), gh)
    assert output.startswith("allowed=false\n")
    assert "forks never run" in summary
    assert len(gh.calls) == 1


def test_main_allows_the_owner_on_an_issue_without_a_lookup(tmp_path: Path) -> None:
    gh = FakeGh(None)
    output, _ = _run(tmp_path, "issue_comment", issue_comment(OWNER, ASK), gh)
    assert output.startswith("allowed=true\n")
    assert gh.calls == []
