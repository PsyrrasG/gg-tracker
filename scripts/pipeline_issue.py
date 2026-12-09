"""Keep one open GitHub issue for a failing data pipeline, and close it on recovery.

    python scripts/pipeline_issue.py --outcome failure|success --repo OWNER/NAME \\
        --run-id ID --run-url URL [--event schedule] [--dry-run] [--simulated]

Run by the `report` job of update-data.yml after every run that wasn't cancelled.

- failure: open an issue labelled `data-pipeline` with the run link and the failing
  steps, or comment on the open one, so repeated failures never pile up duplicates;
- success: if an issue is open, comment that the pipeline recovered and close it. A
  dry run never pushes, so it proves less; it leaves the issue alone.

Uses only the standard library and the `gh` CLI (preinstalled on GitHub runners).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum

LABEL = "data-pipeline"
LABEL_COLOR = "B60205"
LABEL_DESCRIPTION = "Failures of the scheduled data update (update-data.yml)"
TITLE = "Data pipeline failing: update-data.yml"
SEPARATOR = " > "


class GhError(Exception):
    """A `gh` command failed."""


Gh = Callable[[Sequence[str]], str]


class Action(Enum):
    OPEN = "open"
    COMMENT = "comment"
    CLOSE = "close"
    NOTHING = "nothing"


@dataclass(frozen=True)
class Run:
    outcome: str  # "failure" or "success"
    repo: str
    run_id: str
    run_url: str
    event: str = ""
    dry_run: bool = False
    simulated: bool = False


# --- Pure logic ---------------------------------------------------------------------------


def decide(outcome: str, open_issue: int | None, dry_run: bool) -> Action:
    if outcome == "failure":
        return Action.OPEN if open_issue is None else Action.COMMENT
    if outcome == "success" and open_issue is not None and not dry_run:
        return Action.CLOSE
    return Action.NOTHING


def failing_steps(jobs: object) -> list[str]:
    """'job > step' for each failed step in `gh run view --json jobs` output.

    A job that failed with no failed step (a timeout, say) is listed on its own."""
    found: list[str] = []
    entries = jobs.get("jobs") if isinstance(jobs, dict) else None
    for job in entries if isinstance(entries, list) else []:
        if not isinstance(job, dict) or job.get("conclusion") != "failure":
            continue
        steps = job.get("steps")
        failed = [
            str(step.get("name"))
            for step in (steps if isinstance(steps, list) else [])
            if isinstance(step, dict) and step.get("conclusion") == "failure"
        ]
        name = str(job.get("name"))
        found += [f"{name}{SEPARATOR}{step}" for step in failed] or [name]
    return found


def failure_text(run: Run, steps: Sequence[str]) -> str:
    trigger = {"schedule": "The scheduled", "workflow_dispatch": "A manual"}.get(run.event, "A")
    lines = [f"{trigger} run of `update-data.yml` failed: {run.run_url}", ""]
    if run.simulated:
        lines += [
            "> This failure was simulated (`simulate_failure=true`) to test this alert. "
            "Nothing is wrong with the pipeline.",
            "",
        ]
    lines.append("Failed:" if steps else "Failed: see the run log (no failed step reported).")
    lines += [f"- {step}" for step in steps]
    lines += [
        "",
        "The `data` branch was not updated by this run unless its push step succeeded. "
        "Until a run succeeds, readers get the last published data.",
        "",
        "This issue stays open until a run succeeds; later failures are added as comments.",
    ]
    return "\n".join(lines) + "\n"


def recovery_text(run: Run) -> str:
    return f"Recovered: {run.run_url} succeeded. Closing.\n"


# --- gh ---------------------------------------------------------------------------------------


def _gh(args: Sequence[str]) -> str:
    try:
        done = subprocess.run(["gh", *args], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise GhError(f"gh {' '.join(args[:3])} failed: {detail.strip()}") from exc
    return done.stdout


def open_issue_number(gh: Gh, repo: str) -> int | None:
    out = gh(
        [
            *("issue", "list", "--repo", repo, "--label", LABEL, "--state", "open"),
            *("--json", "number", "--jq", "[.[].number] | min // empty"),
        ]
    ).strip()
    return int(out) if out else None


def ensure_label(gh: Gh, repo: str) -> None:
    try:
        gh(
            [
                *("label", "create", LABEL, "--repo", repo),
                *("--color", LABEL_COLOR, "--description", LABEL_DESCRIPTION),
            ]
        )
    except GhError as exc:
        if "already exists" not in str(exc):
            raise


def report(run: Run, gh: Gh) -> str:
    """Act on the run's outcome. Returns a one-line summary of what was done."""
    issue = open_issue_number(gh, run.repo)
    action = decide(run.outcome, issue, run.dry_run)
    if action is Action.NOTHING:
        return f"{run.outcome}: no issue to open or close"
    if action is Action.CLOSE:
        gh(
            [
                *("issue", "close", str(issue), "--repo", run.repo),
                *("--reason", "completed", "--comment", recovery_text(run)),
            ]
        )
        return f"success: closed issue #{issue}"
    jobs = json.loads(gh(["run", "view", run.run_id, "--repo", run.repo, "--json", "jobs"]))
    body = failure_text(run, failing_steps(jobs))
    if action is Action.COMMENT:
        gh(["issue", "comment", str(issue), "--repo", run.repo, "--body", body])
        return f"failure: commented on issue #{issue}"
    ensure_label(gh, run.repo)
    url = gh(
        [
            *("issue", "create", "--repo", run.repo, "--title", TITLE),
            *("--label", LABEL, "--body", body),
        ]
    ).strip()
    return f"failure: opened {url}"


def main(argv: Sequence[str] | None = None, gh: Gh = _gh) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--outcome", choices=["failure", "success"], required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--event", default="")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--simulated", action="store_true")
    args = parser.parse_args(argv)
    run = Run(
        outcome=args.outcome,
        repo=args.repo,
        run_id=args.run_id,
        run_url=args.run_url,
        event=args.event,
        dry_run=args.dry_run,
        simulated=args.simulated,
    )
    try:
        print(report(run, gh))
    except (GhError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
