"""Tests for scripts/agent_run.py: tool allowlist, tool outputs and the run summary."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_run import main, parse, tool_outputs, violations


def _messages(
    work: Path,
    *,
    extra_calls: list[dict[str, object]] | None = None,
    results: dict[str, tuple[str, bool]] | None = None,
    subtype: str = "success",
) -> list[dict[str, object]]:
    calls: list[dict[str, object]] = [
        {
            "type": "tool_use",
            "id": "t1",
            "name": "Read",
            "input": {"file_path": str(work / "facts.json")},
        },
        {
            "type": "tool_use",
            "id": "t2",
            "name": "mcp__gg-tracker__league_overview",
            "input": {"league": "E0"},
        },
        {
            "type": "tool_use",
            "id": "t3",
            "name": "Write",
            "input": {"file_path": str(work / "report.md"), "content": "# x"},
        },
        *(extra_calls or []),
    ]
    outputs = {"t1": ("{...}", False), "t2": ('{"gg_pct": 50.8}', False), "t3": ("ok", False)}
    outputs.update(results or {})
    return [
        {
            "type": "system",
            "subtype": "init",
            "model": "claude-haiku-5-5",
            "mcp_servers": [{"name": "gg-tracker", "status": "connected"}],
        },
        {"type": "assistant", "message": {"id": "m1", "content": calls}},
        {
            "type": "user",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": i,
                        "content": [{"type": "text", "text": t}],
                        "is_error": e,
                    }
                    for i, (t, e) in outputs.items()
                ]
            },
        },
        {
            "type": "result",
            "subtype": subtype,
            "is_error": subtype != "success",
            "num_turns": 4,
            "duration_ms": 31500,
            "usage": {
                "input_tokens": 1000,
                "cache_read_input_tokens": 9000,
                "cache_creation_input_tokens": 500,
                "output_tokens": 700,
            },
        },
    ]


@pytest.fixture
def work(tmp_path: Path) -> Path:
    (tmp_path / "facts.json").write_text("{}", encoding="utf-8")
    (tmp_path / "report.md").write_text("# x\n", encoding="utf-8")
    return tmp_path


def _run(work: Path, messages: list[dict[str, object]]) -> tuple[int, str]:
    execution = work / "execution.json"
    execution.write_text(json.dumps(messages), encoding="utf-8")
    summary = work / "summary.md"
    code = main(
        [
            "--execution",
            str(execution),
            "--report",
            str(work / "report.md"),
            "--read",
            str(work / "facts.json"),
            "--tool-outputs",
            str(work / "tools.json"),
            "--summary",
            str(summary),
        ]
    )
    return code, summary.read_text(encoding="utf-8")


def test_a_clean_run_passes_and_is_summarised(work: Path) -> None:
    code, text = _run(work, _messages(work))
    assert code == 0
    for expected in (
        "| Turns | 4 |",
        "| Duration | 31.5 s |",
        "| Input tokens (incl. cache) | 10,500 |",
        "| Output tokens | 700 |",
        "| gg-tracker MCP server | connected |",
        "Read x1",
        "Write x1",
        "league_overview x1",
    ):
        assert expected in text
    recorded = json.loads((work / "tools.json").read_text(encoding="utf-8"))
    assert recorded == [
        {"tool": "league_overview", "input": {"league": "E0"}, "output": '{"gg_pct": 50.8}'}
    ]


def test_a_tool_outside_the_allowlist_that_ran_fails(work: Path) -> None:
    bash: dict[str, object] = {
        "type": "tool_use",
        "id": "t9",
        "name": "Bash",
        "input": {"command": "env"},
    }
    code, text = _run(
        work, _messages(work, extra_calls=[bash], results={"t9": ("PATH=...", False)})
    )
    assert code == 1
    assert "**Not allowed, but ran:** Bash(env)" in text


def test_a_denied_attempt_is_listed_but_does_not_fail(work: Path) -> None:
    read: dict[str, object] = {
        "type": "tool_use",
        "id": "t9",
        "name": "Read",
        "input": {"file_path": "/etc/passwd"},
    }
    code, text = _run(
        work, _messages(work, extra_calls=[read], results={"t9": ("Permission denied", True)})
    )
    assert code == 0
    assert "Denied by the permission rules (not run): Read(/etc/passwd)" in text


def test_writing_another_file_fails(work: Path) -> None:
    write: dict[str, object] = {
        "type": "tool_use",
        "id": "t9",
        "name": "Write",
        "input": {"file_path": str(work / "other.md"), "content": "x"},
    }
    code, _ = _run(work, _messages(work, extra_calls=[write], results={"t9": ("ok", False)}))
    assert code == 1


def test_a_failed_session_or_missing_report_fails(work: Path) -> None:
    assert _run(work, _messages(work, subtype="error_max_turns"))[0] == 1
    (work / "report.md").unlink()
    assert _run(work, _messages(work))[0] == 1


def test_a_missing_execution_file_fails(work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "--execution",
            str(work / "nope.json"),
            "--report",
            str(work / "report.md"),
            "--tool-outputs",
            str(work / "t.json"),
        ]
    )
    assert code == 1
    assert "no execution file" in capsys.readouterr().err


def test_errored_tool_results_are_not_recorded(work: Path) -> None:
    session = parse(_messages(work, results={"t2": ("Unknown league", True)}))
    assert tool_outputs(session) == []
    assert violations(session, [work / "facts.json"], work / "report.md") == ([], [])
