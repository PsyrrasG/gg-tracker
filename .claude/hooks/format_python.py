"""PostToolUse hook for Edit/Write: format and lint-fix the edited Python file.

Claude Code pipes the hook event as JSON on stdin; `tool_input.file_path` is the
absolute path of the edited file. Only `.py` files inside the project are
touched, so the repo's ruff config applies. If ruff finds problems it cannot
fix, we exit 2 so its output is shown to Claude to fix by hand.

Only real lint findings block. ruff is run with `uv run --no-sync`, so the hook
never syncs or changes the environment, and any other failure (uv can't start,
broken config, ruff crash) is reported without blocking (exit 1): it is not
something Claude can fix in the edited file.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

RUFF_FINDINGS = 1  # `ruff check` exit code when violations remain; 2+ means it failed


def ruff(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["uv", "run", "--no-sync", "--quiet", "ruff", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=50,
        check=False,
    )


def main() -> int:
    try:
        event = json.load(sys.stdin)
        file_path = Path(str(event["tool_input"]["file_path"])).resolve()
    except (ValueError, KeyError, TypeError):
        return 0  # not an event we understand: do nothing
    project_dir = Path(os.environ.get("CLAUDE_PROJECT_DIR", ".")).resolve()

    if file_path.suffix != ".py" or not file_path.is_file():
        return 0
    if not file_path.is_relative_to(project_dir):
        return 0  # outside the repo: our ruff config doesn't apply

    try:
        formatted = ruff("format", str(file_path), cwd=project_dir)
        if formatted.returncode != 0:
            return cannot_run(formatted.stdout + formatted.stderr)
        result = ruff("check", "--fix", str(file_path), cwd=project_dir)
    except (OSError, subprocess.SubprocessError) as exc:
        return cannot_run(str(exc))

    if result.returncode == RUFF_FINDINGS:
        print(f"ruff found unfixable issues:\n{result.stdout}{result.stderr}", file=sys.stderr)
        return 2
    if result.returncode != 0:
        return cannot_run(result.stdout + result.stderr)
    return 0


def cannot_run(detail: str) -> int:
    print(f"format_python hook could not run ruff:\n{detail}", file=sys.stderr)
    return 1  # non-blocking: report, but don't interrupt Claude


if __name__ == "__main__":
    sys.exit(main())
