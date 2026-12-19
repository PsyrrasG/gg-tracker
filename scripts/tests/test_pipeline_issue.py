"""Tests for scripts/pipeline_issue.py: one issue per failing streak, closed on recovery."""

from __future__ import annotations

import json
from collections.abc import Sequence

import pytest

from pipeline_issue import (
    KINDS,
    LABEL,
    Action,
    GhError,
    Run,
    decide,
    failing_steps,
    failure_text,
    main,
    report,
)

REPO = "owner/repo"
URL = "https://github.com/owner/repo/actions/runs/42"
JOBS = {
    "jobs": [
        {
            "name": "build",
            "conclusion": "failure",
            "steps": [
                {"name": "Install dependencies", "conclusion": "success"},
                {"name": "Fetch CSVs (current season)", "conclusion": "failure"},
                {"name": "Build JSON", "conclusion": "skipped"},
            ],
        },
        {"name": "publish", "conclusion": "skipped", "steps": []},
        {"name": "report", "conclusion": None, "steps": []},
    ]
}


def run(outcome: str = "failure", event: str = "", simulated: bool = False) -> Run:
    return Run(outcome, REPO, "42", URL, event=event, simulated=simulated)


class FakeGh:
    """Records calls and answers like `gh`: an open issue number (or none), and run jobs."""

    def __init__(self, open_issue: int | None = None, label_exists: bool = False) -> None:
        self.open_issue = open_issue
        self.label_exists = label_exists
        self.calls: list[list[str]] = []

    def __call__(self, args: Sequence[str]) -> str:
        self.calls.append(list(args))
        match args[:2]:
            case ["issue", "list"]:
                return f"{self.open_issue}\n" if self.open_issue else "\n"
            case ["run", "view"]:
                return json.dumps(JOBS)
            case ["label", "create"] if self.label_exists:
                raise GhError('gh label create failed: label "data-pipeline" already exists')
            case ["issue", "create"]:
                return "https://github.com/owner/repo/issues/7\n"
        return ""

    def verbs(self) -> list[str]:
        return [" ".join(call[:2]) for call in self.calls]

    def call(self, verb: str) -> list[str]:
        return next(c for c in self.calls if " ".join(c[:2]) == verb)


# --- decide ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("outcome", "issue", "dry_run", "expected"),
    [
        ("failure", None, False, Action.OPEN),
        ("failure", 7, False, Action.COMMENT),
        ("failure", None, True, Action.OPEN),  # a failed dry run is still a failure
        ("success", 7, False, Action.CLOSE),
        ("success", 7, True, Action.NOTHING),  # a dry run never pushed, so proves less
        ("success", None, False, Action.NOTHING),
    ],
)
def test_decide(outcome: str, issue: int | None, dry_run: bool, expected: Action) -> None:
    assert decide(outcome, issue, dry_run) is expected


# --- failing steps and text -------------------------------------------------------------------


def test_failing_steps_names_job_and_step() -> None:
    assert failing_steps(JOBS) == ["build > Fetch CSVs (current season)"]


def test_a_failed_job_without_a_failed_step_is_listed_alone() -> None:
    jobs = {"jobs": [{"name": "publish", "conclusion": "failure", "steps": []}]}
    assert failing_steps(jobs) == ["publish"]


def test_failing_steps_tolerates_odd_input() -> None:
    assert failing_steps({}) == []
    assert failing_steps([]) == []
    assert failing_steps({"jobs": ["x", {"conclusion": "failure", "steps": "x"}]}) == ["None"]


def test_failure_text_has_link_trigger_and_steps() -> None:
    text = failure_text(run(event="schedule"), ["build > Fetch CSVs (current season)"])
    assert text.startswith(f"The scheduled run of `update-data.yml` failed: {URL}\n")
    assert "- build > Fetch CSVs (current season)" in text
    assert "simulated" not in text


def test_failure_text_marks_a_simulated_failure() -> None:
    text = failure_text(run(event="workflow_dispatch", simulated=True), [])
    assert text.startswith("A manual run")
    assert "simulated (`simulate_failure=true`)" in text
    assert "no failed step reported" in text


# --- report ---------------------------------------------------------------------------------------


def test_first_failure_creates_label_and_opens_issue() -> None:
    gh = FakeGh()
    assert report(run(), gh) == "failure: opened https://github.com/owner/repo/issues/7"
    assert gh.verbs() == ["issue list", "run view", "label create", "issue create"]
    created = gh.call("issue create")
    assert created[created.index("--label") + 1] == LABEL
    assert URL in created[created.index("--body") + 1]
    listed = gh.call("issue list")
    assert listed[listed.index("--state") + 1] == "open"


def test_an_existing_label_is_fine() -> None:
    gh = FakeGh(label_exists=True)
    assert report(run(), gh).startswith("failure: opened")


def test_other_label_errors_propagate() -> None:
    def gh(args: Sequence[str]) -> str:
        if args[:2] == ["label", "create"]:
            raise GhError("gh label create failed: HTTP 403")
        return FakeGh()(args)

    with pytest.raises(GhError, match="403"):
        report(run(), gh)


def test_repeated_failure_comments_instead_of_opening_a_duplicate() -> None:
    gh = FakeGh(open_issue=7)
    assert report(run(), gh) == "failure: commented on issue #7"
    assert gh.verbs() == ["issue list", "run view", "issue comment"]
    comment = gh.call("issue comment")
    assert comment[2] == "7"
    assert "Fetch CSVs" in comment[comment.index("--body") + 1]


def test_success_after_failure_comments_and_closes() -> None:
    gh = FakeGh(open_issue=7)
    assert report(run("success"), gh) == "success: closed issue #7"
    close = gh.call("issue close")
    assert close[2] == "7"
    assert close[close.index("--comment") + 1] == f"Recovered: {URL} succeeded. Closing.\n"
    assert gh.verbs() == ["issue list", "issue close"]


def test_success_with_nothing_open_does_nothing() -> None:
    gh = FakeGh()
    assert report(run("success"), gh) == "success: no issue to open or close"
    assert gh.verbs() == ["issue list"]


def test_every_call_names_the_repo() -> None:
    gh = FakeGh()
    report(run(), gh)
    for call in gh.calls:
        assert call[call.index("--repo") + 1] == REPO


# --- CLI ------------------------------------------------------------------------------------------


def test_cli(capsys: pytest.CaptureFixture[str]) -> None:
    gh = FakeGh(open_issue=7)
    args = ["--repo", REPO, "--run-id", "42", "--run-url", URL, "--event", "schedule"]
    assert main(["--outcome", "success", "--dry-run", *args], gh) == 0
    assert "no issue to open or close" in capsys.readouterr().out
    assert main(["--outcome", "failure", "--simulated", *args], gh) == 0
    body = gh.call("issue comment")[-1]
    assert "simulated" in body


def test_cli_reports_gh_errors(capsys: pytest.CaptureFixture[str]) -> None:
    def broken(args: Sequence[str]) -> str:
        raise GhError("gh issue list failed: HTTP 401")

    args = ["--outcome", "failure", "--repo", REPO, "--run-id", "42", "--run-url", URL]
    assert main(args, broken) == 1
    assert "HTTP 401" in capsys.readouterr().err


# --- kinds ----------------------------------------------------------------------------------------


def test_weekly_report_kind_uses_its_own_label_title_and_text() -> None:
    gh = FakeGh()
    report(Run("failure", REPO, "42", URL, event="schedule", kind=KINDS["weekly-report"]), gh)
    listed = gh.call("issue list")
    assert listed[listed.index("--label") + 1] == "weekly-report"
    label = gh.call("label create")
    assert label[2] == "weekly-report"
    created = gh.call("issue create")
    assert created[created.index("--title") + 1] == "Weekly report failing: weekly-report.yml"
    body = created[created.index("--body") + 1]
    assert body.startswith(f"The scheduled run of `weekly-report.yml` failed: {URL}")
    assert "grounding check" in body
    assert "data` branch" not in body


def test_kind_flag_selects_the_weekly_report_issue() -> None:
    gh = FakeGh(open_issue=9)
    args = ["--outcome", "success", "--repo", REPO, "--run-id", "42", "--run-url", URL]
    assert main([*args, "--kind", "weekly-report"], gh=gh) == 0
    assert gh.call("issue list")[gh.call("issue list").index("--label") + 1] == "weekly-report"
    assert gh.verbs() == ["issue list", "issue close"]


def test_fixtures_kind_uses_its_own_label_title_and_text() -> None:
    gh = FakeGh()
    report(Run("failure", REPO, "42", URL, event="schedule", kind=KINDS["fixtures-pipeline"]), gh)
    listed = gh.call("issue list")
    assert listed[listed.index("--label") + 1] == "fixtures-pipeline"
    assert gh.call("label create")[2] == "fixtures-pipeline"
    created = gh.call("issue create")
    assert created[created.index("--title") + 1] == "Fixtures pipeline failing: update-fixtures.yml"
    body = created[created.index("--body") + 1]
    assert body.startswith(f"The scheduled run of `update-fixtures.yml` failed: {URL}")
    assert "fixtures.json" in body


def test_a_fixtures_success_never_closes_the_data_pipeline_issue() -> None:
    """The two workflows run on the same mornings; each closes only its own issue."""
    gh = FakeGh(open_issue=9)
    args = ["--outcome", "success", "--repo", REPO, "--run-id", "42", "--run-url", URL]
    assert main([*args, "--kind", "fixtures-pipeline"], gh=gh) == 0
    listed = gh.call("issue list")
    assert listed[listed.index("--label") + 1] == "fixtures-pipeline"


def test_every_kind_has_its_own_label_and_workflow() -> None:
    assert len({k.label for k in KINDS.values()}) == len(KINDS)
    assert len({k.workflow for k in KINDS.values()}) == len(KINDS)


def test_default_kind_is_the_data_pipeline() -> None:
    assert run().kind is KINDS["data-pipeline"]
    assert LABEL == "data-pipeline"
