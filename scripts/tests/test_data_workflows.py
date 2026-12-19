"""Dry checks of the two workflows that write the data branch (ADR-0006 amendment 2,
ADR-0015 amendment 1): schedules, shared concurrency, permissions, where the API token
may appear, pinned actions, the order of the results checks, and the `now` input check
(run with bash)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
RESULTS = "update-data.yml"
FIXTURES = "update-fixtures.yml"
SECRET = "secrets.FOOTBALL_DATA_ORG_TOKEN"


def text(name: str) -> str:
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def load(name: str) -> dict[Any, Any]:
    doc: dict[Any, Any] = yaml.safe_load(text(name))
    return doc


def triggers(doc: dict[Any, Any]) -> dict[str, Any]:
    # PyYAML reads the bare key `on` as the boolean True (YAML 1.1).
    found: dict[str, Any] = doc[True]
    return found


def steps(doc: dict[Any, Any], job: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = doc["jobs"][job]["steps"]
    return found


def step_names(doc: dict[Any, Any], job: str) -> list[str]:
    return [str(s.get("name")) for s in steps(doc, job)]


def test_results_run_after_each_window_ends() -> None:
    assert triggers(load(RESULTS))["schedule"] == [{"cron": "17 6 * * 2,5"}]


def test_fixtures_run_after_results_on_the_same_days() -> None:
    assert triggers(load(FIXTURES))["schedule"] == [{"cron": "47 7 * * 2,5"}]


@pytest.mark.parametrize("name", [RESULTS, FIXTURES])
def test_both_writers_share_one_queued_concurrency_group(name: str) -> None:
    assert load(name)["concurrency"] == {"group": "data-branch", "cancel-in-progress": False}


@pytest.mark.parametrize("name", [RESULTS, FIXTURES])
def test_both_can_be_run_by_hand_as_a_dry_run(name: str) -> None:
    inputs = triggers(load(name))["workflow_dispatch"]["inputs"]
    assert inputs["dry_run"]["default"] is False
    assert inputs["simulate_failure"]["default"] is False


@pytest.mark.parametrize("name", [RESULTS, FIXTURES])
def test_only_publish_may_write_contents(name: str) -> None:
    doc = load(name)
    assert doc["permissions"] == {"contents": "read"}
    for job_name, job in doc["jobs"].items():
        perms = job.get("permissions", {})
        if job_name == "publish":
            assert perms == {"contents": "write"}
        else:
            assert perms.get("contents", "read") == "read", job_name


@pytest.mark.parametrize("name", [RESULTS, FIXTURES])
def test_every_action_is_pinned_to_a_commit(name: str) -> None:
    uses = re.findall(r"uses:\s*(\S+)", text(name))
    assert uses
    for ref in uses:
        if ref.startswith("./"):
            continue
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), ref


def test_the_token_reaches_only_the_fetch_step() -> None:
    assert SECRET not in text(RESULTS)
    assert text(FIXTURES).count(SECRET) == 1
    doc = load(FIXTURES)
    holders = [
        (job, s["name"])
        for job in doc["jobs"]
        for s in doc["jobs"][job].get("steps", [])
        if SECRET in str(s)
    ]
    assert holders == [("build", "Fetch fixtures (football-data.org)")]
    step = next(s for s in steps(doc, "build") if s["name"] == holders[0][1])
    assert step["env"] == {
        "FOOTBALL_DATA_ORG_TOKEN": "${{ secrets.FOOTBALL_DATA_ORG_TOKEN }}",
        "NOW": "${{ steps.now.outputs.now }}",
    }
    assert "env" not in doc and "env" not in doc["jobs"]["build"]


def test_fixtures_publish_never_creates_the_branch_and_syncs_only_fixtures() -> None:
    publish = text(FIXTURES).split("\n  publish:\n", 1)[1].split("\n  deploy-site:\n", 1)[0]
    assert "--orphan" not in publish
    assert "publish_data.py sync-fixtures" in publish
    assert "publish_data.py sync " not in publish


def test_each_workflow_reports_to_its_own_issue() -> None:
    assert "--kind" not in text(RESULTS)  # the default, data-pipeline
    assert "pipeline_issue.py --kind fixtures-pipeline" in text(FIXTURES)


def test_results_are_checked_for_completeness_before_upload() -> None:
    names = step_names(load(RESULTS), "build")
    build = names.index("Build JSON")
    fetch = names.index("Fetch the published fixtures (the window that just ended)")
    check = names.index("Check every fixture of the ended window has a result")
    upload = names.index("Upload site JSON")
    assert build < fetch < check < upload


def test_the_completeness_check_can_only_be_skipped_by_hand() -> None:
    doc = load(RESULTS)
    skip = triggers(doc)["workflow_dispatch"]["inputs"]["skip_completeness"]
    assert skip["default"] is False
    check = next(
        s for s in steps(doc, "build") if s.get("name", "").startswith("Check every fixture")
    )
    assert check["if"] == "${{ !inputs.skip_completeness }}"
    assert "scripts/check_results_complete.py" in check["run"]


def by_name(doc: dict[Any, Any], name: str) -> dict[str, Any]:
    [step] = [s for s in steps(doc, "build") if s.get("name") == name]
    return step


def test_now_is_an_optional_manual_input_checked_before_anything_runs() -> None:
    doc = load(FIXTURES)
    now = triggers(doc)["workflow_dispatch"]["inputs"]["now"]
    assert now["type"] == "string"
    assert now["default"] == ""
    assert not now.get("required", False)
    assert text(FIXTURES).count("inputs.now") == 1
    check = by_name(doc, "Check the now input")
    fetch = by_name(doc, "Fetch fixtures (football-data.org)")
    assert check["id"] == "now"
    assert check["env"] == {"REQUESTED": "${{ inputs.now }}"}
    assert fetch["env"]["NOW"] == "${{ steps.now.outputs.now }}"
    for step in (check, fetch):
        assert "${{" not in step["run"]
    assert fetch["run"] == 'uv run gg-tracker fixtures --out site-data ${NOW:+--now "$NOW"}'
    names = step_names(doc, "build")
    assert names.index("Check the now input") < names.index("Check out main")
    assert names.index("Check the now input") < names.index(fetch["name"])


def run_now_check(tmp_path: Path, value: str) -> tuple[int, str, str]:
    script = by_name(load(FIXTURES), "Check the now input")["run"]
    output = tmp_path / "github_output"
    output.write_text("", encoding="utf-8")
    bash = shutil.which("bash")
    assert bash is not None
    done = subprocess.run(
        [bash, "-e", "-c", script],
        env={"PATH": os.environ.get("PATH", ""), "REQUESTED": value, "GITHUB_OUTPUT": str(output)},
        capture_output=True,
        text=True,
        check=False,
    )
    return done.returncode, done.stdout, output.read_text(encoding="utf-8")


needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


@needs_bash
@pytest.mark.parametrize("value", ["", "2026-12-18T00:00:00Z"])
def test_the_now_check_accepts_empty_or_a_utc_timestamp(tmp_path: Path, value: str) -> None:
    code, stdout, output = run_now_check(tmp_path, value)
    assert code == 0, stdout
    assert output == f"now={value}\n"


@needs_bash
@pytest.mark.parametrize(
    "value",
    [
        "2026-12-18",
        "2026-12-18T00:00:00",
        "2026-12-18T00:00:00+00:00",
        "2026-12-18 00:00:00Z",
        "2026-12-18T00:00:00.000Z",
        "Saturday",
        "2026-12-18T00:00:00Z; echo hi",
        "2026-12-18T00:00:00Z\nnow=1999-01-01T00:00:00Z",
    ],
)
def test_the_now_check_rejects_anything_else(tmp_path: Path, value: str) -> None:
    code, stdout, output = run_now_check(tmp_path, value)
    assert code == 1
    assert stdout.startswith("::error title=Bad now input::Not a UTC timestamp")
    assert output == ""
