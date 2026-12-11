"""Decide whether an @claude mention may start the assistant (ADR-0014).

    python3 -I scripts/claude_gate.py   # in the `gate` job of claude.yml

Reads the event from $GITHUB_EVENT_PATH ($GITHUB_EVENT_NAME, $GITHUB_REPOSITORY) and
appends `allowed=true|false` and `reason=...` to $GITHUB_OUTPUT, and the reason to the
job summary. Allowed only when all of these hold:

- the event is a new issue or PR comment, a new review comment, or a submitted review;
- its author is the repository owner (OWNER), so no one else, and no bot, can start it;
- its text contains PHRASE;
- on a pull request, the head branch is in this repository, never a fork. An
  `issue_comment` event doesn't say where a PR's head is, so it is looked up with `gh`;
  if the lookup fails or the fork was deleted, the answer is no.

The workflow's job-level `if:` makes the same checks (except the lookup) so that most
events never start a runner; this script repeats them as a second layer. Standard
library and the `gh` CLI only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

OWNER: Final = "PsyrrasG"
PHRASE: Final = "@claude"
ACTIONS: Final = {
    "issue_comment": "created",
    "pull_request_review_comment": "created",
    "pull_request_review": "submitted",
}


class GhError(Exception):
    """A `gh` command failed."""


Gh = Callable[[Sequence[str]], str]


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str


def _get(data: object, *path: str) -> object:
    for key in path:
        if not isinstance(data, Mapping):
            return None
        data = data.get(key)
    return data


def needs_head_lookup(event_name: str, event: Mapping[str, object]) -> bool:
    """An issue_comment on a pull request: the payload doesn't name the head repository."""
    return event_name == "issue_comment" and _get(event, "issue", "pull_request") is not None


def decide(
    event_name: str, event: Mapping[str, object], repository: str, head_repo: str | None
) -> Decision:
    """Whether to run, and why. `head_repo` is the looked-up head of an issue_comment PR."""
    if event_name not in ACTIONS:
        return Decision(False, f"{event_name} events don't start the assistant")
    if event.get("action") != ACTIONS[event_name]:
        return Decision(False, f"{event_name} action {event.get('action')!r} is ignored")
    item = "review" if event_name == "pull_request_review" else "comment"
    author = _get(event, item, "user", "login")
    if author != OWNER:
        return Decision(False, f"{item} by {author!r}: only {OWNER} can use {PHRASE}")
    body = _get(event, item, "body")
    if not isinstance(body, str) or PHRASE.lower() not in body.lower():
        return Decision(False, f"the {item} doesn't mention {PHRASE}")

    if event_name == "issue_comment":
        if not needs_head_lookup(event_name, event):
            return Decision(True, f"{OWNER} mentioned {PHRASE} on an issue")
        head = head_repo
    else:
        head_value = _get(event, "pull_request", "head", "repo", "full_name")
        head = head_value if isinstance(head_value, str) else None
    if head is None:
        return Decision(False, "the pull request's head repository is unknown (deleted fork?)")
    if head != repository:
        return Decision(
            False, f"the pull request comes from {head}, not {repository}: forks never run"
        )
    return Decision(True, f"{OWNER} mentioned {PHRASE} on a pull request from {repository}")


def _gh(args: Sequence[str]) -> str:
    try:
        done = subprocess.run(["gh", *args], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise GhError(f"gh {' '.join(args[:3])} failed: {detail.strip()}") from exc
    return done.stdout


def head_repository(gh: Gh, repository: str, number: object) -> str | None:
    try:
        out = gh(["api", f"repos/{repository}/pulls/{number}", "--jq", ".head.repo.full_name"])
    except GhError:
        return None
    name = out.strip()
    return name if name and name != "null" else None


def main(environ: Mapping[str, str] = os.environ, gh: Gh = _gh) -> int:
    event_name = environ.get("GITHUB_EVENT_NAME", "")
    repository = environ.get("GITHUB_REPOSITORY", "")
    event = json.loads(Path(environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    if not isinstance(event, dict):
        event = {}
    head = None
    if needs_head_lookup(event_name, event):
        head = head_repository(gh, repository, _get(event, "issue", "number"))
    decision = decide(event_name, event, repository, head)
    verdict = "allowed" if decision.allowed else "refused"
    print(f"{verdict}: {decision.reason}")
    if output := environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as out:
            out.write(f"allowed={'true' if decision.allowed else 'false'}\n")
            out.write(f"reason={decision.reason.replace(chr(10), ' ')}\n")
    if summary := environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as out:
            out.write(f"### @claude gate\n\n{verdict}: {decision.reason}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
