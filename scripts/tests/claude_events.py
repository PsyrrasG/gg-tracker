"""Sample GitHub events for the @claude gate tests: who commented, where, and from which repo.

Payloads keep only the fields the gate and claude.yml read, shaped like GitHub's.
"""

from __future__ import annotations

from dataclasses import dataclass

REPO = "PsyrrasG/gg-tracker"
FORK = "someone-else/gg-tracker"
OWNER = "PsyrrasG"


def _user(login: str) -> dict[str, object]:
    return {"login": login, "type": "Bot" if login.endswith("[bot]") else "User"}


def issue_comment(author: str, body: str, *, on_pr: bool = False) -> dict[str, object]:
    issue: dict[str, object] = {"number": 7, "title": "An issue", "user": _user(OWNER)}
    if on_pr:
        issue["pull_request"] = {"url": f"https://api.github.com/repos/{REPO}/pulls/7"}
    return {
        "action": "created",
        "issue": issue,
        "comment": {"id": 1, "body": body, "user": _user(author)},
        "repository": {"full_name": REPO},
        "sender": _user(author),
    }


def _pull_request(head_repo: str | None) -> dict[str, object]:
    repo = None if head_repo is None else {"full_name": head_repo}
    return {
        "number": 7,
        "head": {"ref": "feature", "repo": repo},
        "base": {"repo": {"full_name": REPO}},
    }


def review_comment(author: str, body: str, head_repo: str | None) -> dict[str, object]:
    return {
        "action": "created",
        "comment": {"id": 2, "body": body, "user": _user(author), "path": "README.md"},
        "pull_request": _pull_request(head_repo),
        "repository": {"full_name": REPO},
        "sender": _user(author),
    }


def review(author: str, body: str | None, head_repo: str | None) -> dict[str, object]:
    return {
        "action": "submitted",
        "review": {"id": 3, "body": body, "state": "commented", "user": _user(author)},
        "pull_request": _pull_request(head_repo),
        "repository": {"full_name": REPO},
        "sender": _user(author),
    }


@dataclass(frozen=True)
class Case:
    id: str
    event_name: str
    event: dict[str, object]
    head_lookup: str | None
    """What the API says the PR's head repository is (issue_comment on a PR only)."""
    allowed: bool


ASK = "@claude please add a test"

CASES = [
    # The owner, same repository: runs.
    Case("owner-issue", "issue_comment", issue_comment(OWNER, ASK), None, True),
    Case("owner-pr-comment", "issue_comment", issue_comment(OWNER, ASK, on_pr=True), REPO, True),
    Case(
        "owner-review-comment",
        "pull_request_review_comment",
        review_comment(OWNER, ASK, REPO),
        None,
        True,
    ),
    Case("owner-review", "pull_request_review", review(OWNER, ASK, REPO), None, True),
    Case(
        "owner-mixed-case-phrase",
        "issue_comment",
        issue_comment(OWNER, "Hey @Claude, look"),
        None,
        True,
    ),
    # The owner on a fork's pull request: never.
    Case(
        "owner-fork-pr-comment", "issue_comment", issue_comment(OWNER, ASK, on_pr=True), FORK, False
    ),
    Case(
        "owner-fork-review-comment",
        "pull_request_review_comment",
        review_comment(OWNER, ASK, FORK),
        None,
        False,
    ),
    Case("owner-fork-review", "pull_request_review", review(OWNER, ASK, FORK), None, False),
    Case("owner-deleted-fork-review", "pull_request_review", review(OWNER, ASK, None), None, False),
    Case(
        "owner-pr-lookup-failed",
        "issue_comment",
        issue_comment(OWNER, ASK, on_pr=True),
        None,
        False,
    ),
    # Anyone else, or a bot: never.
    Case("stranger-issue", "issue_comment", issue_comment("stranger", ASK), None, False),
    Case(
        "stranger-pr-comment",
        "issue_comment",
        issue_comment("stranger", ASK, on_pr=True),
        REPO,
        False,
    ),
    Case(
        "stranger-review-comment",
        "pull_request_review_comment",
        review_comment("stranger", ASK, REPO),
        None,
        False,
    ),
    Case("stranger-review", "pull_request_review", review("stranger", ASK, REPO), None, False),
    Case("lookalike-login", "issue_comment", issue_comment("PsyrrasG-bot", ASK), None, False),
    Case("actions-bot", "issue_comment", issue_comment("github-actions[bot]", ASK), None, False),
    Case("claude-bot", "issue_comment", issue_comment("claude[bot]", ASK), None, False),
    # The owner without the phrase: nothing to do.
    Case("owner-no-phrase", "issue_comment", issue_comment(OWNER, "Looks good"), None, False),
    Case("owner-empty-review", "pull_request_review", review(OWNER, None, REPO), None, False),
]
