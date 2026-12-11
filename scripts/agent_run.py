"""Summarise a Claude Code Action run of the weekly-report agent, and check its tool use.

    python scripts/agent_run.py --execution EXECUTION.json --report REPORT.md \\
        --read FACTS.json --read SKILL.md --tool-outputs OUT.json \\
        [--summary $GITHUB_STEP_SUMMARY] [--model NAME]

EXECUTION.json is the action's `execution_file` output: a JSON list of the session's
messages. This script:

- writes the gg-tracker tool results to OUT.json, so the grounding check can accept
  numbers the agent got from the tools (scripts/report_grounding.py --tool-outputs);
- appends turns, tokens, duration and tool calls to the job summary;
- fails (exit 1) if the session failed, if no report was written, or if any tool other
  than the gg-tracker tools, Read of the given files and Write of the report ran.
  Attempts that the permission rules denied are listed but are not failures: the
  rules did their job.

Standard library only, so it runs on the runner's Python with `python3 -I`.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

MCP_PREFIX: Final = "mcp__gg-tracker__"


class RunError(Exception):
    """The execution file can't be read."""


@dataclass
class ToolCall:
    id: str
    name: str
    input: Mapping[str, object]
    output: str = ""
    is_error: bool = False


@dataclass
class Session:
    calls: list[ToolCall] = field(default_factory=list)
    result: Mapping[str, object] = field(default_factory=dict)
    model: str = ""
    mcp_status: str = "unknown"


def _text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return ""


def _content(message: Mapping[str, object]) -> list[Mapping[str, object]]:
    inner = message.get("message")
    blocks = inner.get("content") if isinstance(inner, dict) else None
    return [b for b in blocks if isinstance(b, dict)] if isinstance(blocks, list) else []


def parse(messages: object) -> Session:
    if not isinstance(messages, list):
        raise RunError("the execution file is not a JSON list of messages")
    session = Session()
    by_id: dict[str, ToolCall] = {}
    for message in messages:
        if not isinstance(message, dict):
            continue
        kind = message.get("type")
        if kind == "system" and message.get("subtype") == "init":
            session.model = str(message.get("model", ""))
            servers = message.get("mcp_servers")
            for server in servers if isinstance(servers, list) else []:
                if isinstance(server, dict) and server.get("name") == "gg-tracker":
                    session.mcp_status = str(server.get("status", "unknown"))
        elif kind == "assistant":
            for block in _content(message):
                if block.get("type") == "tool_use":
                    raw = block.get("input")
                    call = ToolCall(
                        id=str(block.get("id", "")),
                        name=str(block.get("name", "")),
                        input=raw if isinstance(raw, dict) else {},
                    )
                    session.calls.append(call)
                    by_id[call.id] = call
        elif kind == "user":
            for block in _content(message):
                if block.get("type") == "tool_result":
                    found = by_id.get(str(block.get("tool_use_id", "")))
                    if found is not None:
                        found.output = _text(block.get("content"))
                        found.is_error = bool(block.get("is_error", False))
        elif kind == "result":
            session.result = message
    return session


def _path(call: ToolCall) -> Path | None:
    value = call.input.get("file_path")
    return Path(str(value)).resolve() if value else None


def allowed(call: ToolCall, reads: Sequence[Path], report: Path) -> bool:
    if call.name.startswith(MCP_PREFIX):
        return True
    if call.name == "Read":
        return _path(call) in reads
    if call.name == "Write":
        return _path(call) == report
    return False


def violations(
    session: Session, reads: Sequence[Path], report: Path
) -> tuple[list[str], list[str]]:
    """(tools that ran though not allowed, attempts that were denied)."""
    ran: list[str] = []
    denied: list[str] = []
    for call in session.calls:
        if allowed(call, reads, report):
            continue
        target = call.input.get("file_path") or call.input.get("command") or ""
        label = f"{call.name}({target})" if target else call.name
        (denied if call.is_error else ran).append(label)
    return ran, denied


def tool_outputs(session: Session) -> list[dict[str, object]]:
    return [
        {"tool": c.name.removeprefix(MCP_PREFIX), "input": dict(c.input), "output": c.output}
        for c in session.calls
        if c.name.startswith(MCP_PREFIX) and not c.is_error
    ]


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def summary(session: Session, model: str, ran: Sequence[str], denied: Sequence[str]) -> str:
    result = session.result
    usage = result.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    tokens_in = sum(
        _int(usage.get(k))
        for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )
    calls = Counter(c.name.removeprefix(MCP_PREFIX) for c in session.calls)
    rows = [
        ("Model", session.model or model or "unknown"),
        ("Outcome", str(result.get("subtype", "no result message"))),
        ("Turns", str(_int(result.get("num_turns")))),
        ("Duration", f"{_int(result.get('duration_ms')) / 1000:.1f} s"),
        ("Input tokens (incl. cache)", f"{tokens_in:,}"),
        ("Output tokens", f"{_int(usage.get('output_tokens')):,}"),
        ("gg-tracker MCP server", session.mcp_status),
        ("Tool calls", ", ".join(f"{n} x{k}" for n, k in sorted(calls.items())) or "none"),
    ]
    lines = ["### Agent run", "", "| | |", "|---|---|"]
    lines += [f"| {name} | {value} |" for name, value in rows]
    if denied:
        lines += ["", "Denied by the permission rules (not run): " + ", ".join(denied)]
    if ran:
        lines += ["", "**Not allowed, but ran:** " + ", ".join(ran)]
    lines.append(
        "\nRuns on the owner's Claude plan (`claude_code_oauth_token`); no per-token API billing.\n"
    )
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--execution", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--read", type=Path, action="append", default=[], help="readable file")
    parser.add_argument("--tool-outputs", type=Path, required=True)
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--model", default="")
    args = parser.parse_args(argv)

    try:
        if not args.execution.is_file():
            raise RunError(f"no execution file at {args.execution}")
        session = parse(json.loads(args.execution.read_text(encoding="utf-8")))
    except (RunError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    report = args.report.resolve()
    ran, denied = violations(session, [p.resolve() for p in args.read], report)
    args.tool_outputs.parent.mkdir(parents=True, exist_ok=True)
    args.tool_outputs.write_text(json.dumps(tool_outputs(session), indent=2) + "\n", "utf-8")
    text = summary(session, args.model, ran, denied)
    print(text, end="")
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as out:
            out.write(text)

    problems = []
    if session.result.get("is_error") or session.result.get("subtype") != "success":
        problems.append(
            f"the session did not succeed ({session.result.get('subtype', 'no result')})"
        )
    if ran:
        problems.append("tools outside the allowlist ran: " + ", ".join(ran))
    if not report.is_file():
        problems.append(f"no report was written to {args.report}")
    for problem in problems:
        print(f"Error: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
