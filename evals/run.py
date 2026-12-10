"""Run the MCP tool evals against Claude Code, headless, and write a Markdown report.

    uv run python evals/run.py [--model haiku] [--only typo,screening] [--repeat N]
                               [--max-turns 4] [--out evals/results/2026-12-10.md]

Each case runs `claude -p` with only the gg-tracker MCP server (reading the golden fixture
data through GG_TRACKER_DATA_URL), no built-in tools, from an empty temp directory so no
project CLAUDE.md is loaded. This uses your Claude plan: one case is one short session.
`claude --help` has no max-turns flag, so the runner counts assistant turns in the
stream-json transcript and stops a session that goes past --max-turns (graded as failed).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import cast

from derive import ROOT, Value, derive, stage_data
from grading import Case, Grade, fill, grade, load_cases, short_tool

EVALS = Path(__file__).resolve().parent
CASES = EVALS / "cases.yaml"
TRANSCRIPTS = EVALS / ".transcripts"  # gitignored; raw stream-json per run
TIMEOUT_S = 240

Json = dict[str, object]


@dataclass
class Run:
    case: Case
    rep: int
    answer: str = ""
    tool_calls: list[str] = field(default_factory=list)
    turns: int = 0
    duration_s: float = 0.0
    usage: Json = field(default_factory=dict)
    error: str | None = None
    grade: Grade | None = None


def claude_command(question: str, model: str, mcp_config: str) -> list[str]:
    """The headless invocation; every flag is listed in `claude --help`."""
    return [
        "claude",
        "-p",
        question,
        "--model",
        model,
        "--output-format",
        "stream-json",
        "--verbose",  # stream-json in print mode needs it
        "--mcp-config",
        mcp_config,
        "--strict-mcp-config",
        "--tools",
        "",  # no built-in tools
        "--allowedTools",
        "mcp__gg-tracker",
        "--permission-mode",
        "dontAsk",
        "--setting-sources",
        "",
        "--disable-slash-commands",
        "--no-session-persistence",
    ]


def mcp_config(data_dir: Path) -> str:
    server = {
        "command": "uv",
        "args": ["run", "--quiet", "--no-sync", "--directory", str(ROOT), "gg-tracker-mcp"],
        "env": {"GG_TRACKER_DATA_URL": str(data_dir)},
    }
    return json.dumps({"mcpServers": {"gg-tracker": server}})


def read_event(line: str, run: Run, message_ids: set[str]) -> None:
    """Fold one stream-json event into the run: tool calls, turns, final answer, usage."""
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return
    if not isinstance(event, dict):
        return
    event = cast(Json, event)
    if event.get("type") == "assistant":
        message = event.get("message")
        if isinstance(message, dict):
            message = cast(Json, message)
            if isinstance(mid := message.get("id"), str):
                message_ids.add(mid)
            content = message.get("content")
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    run.tool_calls.append(str(block.get("name", "")))
        run.turns = len(message_ids)
    elif event.get("type") == "result":
        run.answer = str(event.get("result") or "")
        if isinstance(usage := event.get("usage"), dict):
            run.usage = cast(Json, usage)
        for key in ("num_turns", "total_cost_usd", "duration_ms"):
            if key in event:
                run.usage[key] = event[key]
        if event.get("is_error"):
            run.error = f"claude reported an error: {event.get('subtype')}"


def run_case(run: Run, model: str, config: str, max_turns: int, workdir: Path) -> None:
    question = run.case.question
    cmd = claude_command(question, model, config)
    TRANSCRIPTS.mkdir(exist_ok=True)
    log = TRANSCRIPTS / f"{run.case.id}-{run.rep}.jsonl"
    message_ids: set[str] = set()
    start = time.monotonic()
    with (
        log.open("w", encoding="utf-8") as out,
        subprocess.Popen(
            cmd,
            cwd=workdir,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
        ) as proc,
    ):
        assert proc.stdout is not None
        for line in proc.stdout:
            out.write(line)
            read_event(line, run, message_ids)
            if run.turns > max_turns:
                proc.terminate()
                run.error = f"stopped: more than {max_turns} turns"
                break
            if time.monotonic() - start > TIMEOUT_S:
                proc.terminate()
                run.error = f"stopped: over {TIMEOUT_S}s"
                break
        _, stderr = proc.communicate()
        if proc.returncode not in (0, None) and run.error is None and not run.answer:
            run.error = f"exit {proc.returncode}: {stderr.strip()[:300]}"
    run.duration_s = time.monotonic() - start


def input_tokens(usage: Json) -> str:
    """Input tokens including cache reads and writes (input_tokens alone excludes them)."""
    keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    counts = [v for k in keys if isinstance(v := usage.get(k), int)]
    return str(sum(counts)) if counts else "?"


def pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f} %)" if d else "0/0"


def excerpt(text: str, limit: int = 300) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit] + "…"


def report(runs: list[Run], model: str, values: dict[str, Value]) -> str:
    graded = [r for r in runs if r.grade]
    tools_ok = sum(1 for r in graded if r.grade and r.grade.tools_ok)
    answers_ok = sum(1 for r in graded if r.grade and r.grade.answer_ok)
    passed = sum(1 for r in graded if r.grade and r.grade.passed and not r.error)
    lines = [
        f"# MCP tool evals: {date.today().isoformat()}",
        "",
        f"Model `{model}` via `claude -p`, gg-tracker MCP server only, golden fixture data "
        "(2026-27 snapshot to 2026-12-03). Graded deterministically by `evals/grading.py`.",
        "",
        f"- **Passed:** {pct(passed, len(runs))}",
        f"- **Tool selection:** {pct(tools_ok, len(runs))}",
        f"- **Answer checks:** {pct(answers_ok, len(runs))}",
        "",
        "| Case | Category | Run | Result | Tools called | Calls | Turns | Time (s) "
        "| Tokens in/out |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in runs:
        ok = bool(r.grade and r.grade.passed and not r.error)
        tokens = f"{input_tokens(r.usage)}/{r.usage.get('output_tokens', '?')}"
        called = ", ".join(short_tool(t) for t in r.tool_calls) or "none"
        lines.append(
            f"| {r.case.id} | {r.case.category} | {r.rep} | {'pass' if ok else '**fail**'} "
            f"| {called} | {len(r.tool_calls)} | {r.turns} | {r.duration_s:.1f} | {tokens} |"
        )
    failures = [r for r in runs if not (r.grade and r.grade.passed) or r.error]
    if failures:
        lines += ["", "## Failures", ""]
        for r in failures:
            reasons = ([r.error] if r.error else []) + (r.grade.failures if r.grade else [])
            lines += [
                f"### {r.case.id} (run {r.rep})",
                "",
                f"**Question:** {fill(r.case.question, values)}",
                "",
                *[f"- {reason}" for reason in reasons],
                "",
                f"> {excerpt(r.answer) or '(no answer)'}",
                "",
            ]
    lines += [
        "",
        "---",
        "",
        "*Data: [football-data.co.uk](https://www.football-data.co.uk/). Descriptive "
        "statistics, not betting advice. If you gamble, only stake what you can afford to "
        "lose; support: [BeGambleAware](https://www.begambleaware.org/).*",
        "",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--model", default="haiku", help="claude --model value (default haiku)")
    parser.add_argument("--only", default="", help="comma-separated case ids to run")
    parser.add_argument("--repeat", type=int, default=1, help="runs per case (default 1)")
    parser.add_argument("--max-turns", type=int, default=4)
    parser.add_argument("--out", type=Path, default=None, help="report path")
    args = parser.parse_args(argv)

    cases = load_cases(CASES)
    if args.only:
        wanted = {c.strip() for c in args.only.split(",") if c.strip()}
        if unknown := wanted - {c.id for c in cases}:
            parser.error(f"unknown case ids: {', '.join(sorted(unknown))}")
        cases = [c for c in cases if c.id in wanted]
    values = derive()
    suffix = f"-{'-'.join(c.id for c in cases)}" if args.only else ""
    out = args.out or EVALS / "results" / f"{date.today().isoformat()}{suffix}.md"

    runs: list[Run] = []
    with tempfile.TemporaryDirectory(prefix="gg-evals-") as tmp:
        data_dir = stage_data(Path(tmp) / "data")
        workdir = Path(tmp) / "work"
        workdir.mkdir()
        config = mcp_config(data_dir)
        for case in cases:
            case = case.model_copy(update={"question": fill(case.question, values)})
            for rep in range(1, args.repeat + 1):
                run = Run(case=case, rep=rep)
                print(f"{case.id} #{rep} …", end=" ", flush=True, file=sys.stderr)
                run_case(run, args.model, config, args.max_turns, workdir)
                run.grade = grade(case, run.answer, run.tool_calls, values)
                ok = run.grade.passed and not run.error
                print("pass" if ok else f"FAIL {run.error or ''}", file=sys.stderr)
                runs.append(run)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report(runs, args.model, values), encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}", file=sys.stderr)
    return 0 if all(r.grade and r.grade.passed and not r.error for r in runs) else 1


if __name__ == "__main__":
    os.environ.pop("CLAUDECODE", None)  # allow running from inside a Claude Code session
    raise SystemExit(main())
