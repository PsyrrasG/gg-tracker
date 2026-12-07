"""PreToolUse hook for Bash: block dangerous commands before they run.

Claude Code pipes the hook event as JSON on stdin. We read `tool_input.command`
and exit 2 with a reason on stderr to block the call; Claude sees that reason.

Blocks: sudo, rm -rf (any flag spelling), git force-push, git push to main,
and curl/wget piped into a shell.

Known limitation: commands hidden inside `bash -c '...'`, `eval`, scripts, etc.
are not analysed. This is a guardrail against mistakes, not a sandbox.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from pathlib import PurePath

PROTECTED_BRANCH = "main"

# Split a command line into simple commands at shell operators/substitutions.
SEGMENT_SPLIT = re.compile(r"\|\||&&|[;|&\n()`]|\$\(")
# curl/wget output piped into a shell, e.g. `curl -sL x | sudo bash`.
PIPE_TO_SHELL = re.compile(r"\b(curl|wget)\b[^\n]*\|\s*(sudo\s+)?(ba|z|da|k)?sh\b")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
FORCE_FLAGS = ("--force", "--force-with-lease", "--force-if-includes", "--mirror")


def tokens_of(segment: str) -> list[str]:
    """Tokenise one simple command, dropping leading VAR=value assignments."""
    try:
        tokens = shlex.split(segment)
    except ValueError:  # unbalanced quotes etc.: fall back to whitespace split
        tokens = segment.split()
    while tokens and ASSIGNMENT.match(tokens[0]):
        tokens.pop(0)
    return tokens


def current_branch(cwd: str) -> str | None:
    """Branch checked out in `cwd`, or None if it can't be determined."""
    try:
        out = subprocess.run(
            # symbolic-ref (unlike rev-parse) also works before the first commit.
            ["git", "-C", cwd, "symbolic-ref", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def check_rm(args: list[str]) -> str | None:
    recursive = force = False
    for arg in args:
        if arg == "--":
            break
        if arg in ("--recursive",):
            recursive = True
        elif arg == "--force":
            force = True
        elif arg.startswith("-") and not arg.startswith("--"):
            recursive |= "r" in arg or "R" in arg
            force |= "f" in arg
    return "`rm -rf` is not allowed; delete specific files instead" if recursive and force else None


def check_git(args: list[str], cwd: str) -> str | None:
    # Skip git's global options (`-C dir`, `-c key=val`) to find the subcommand.
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ("-C", "-c") else 1
    if i >= len(args) or args[i] != "push":
        return None
    push_args = args[i + 1 :]
    flags = [a for a in push_args if a.startswith("-")]
    positional = [a for a in push_args if not a.startswith("-")]
    refspecs = positional[1:]  # positional[0] is the remote

    for flag in flags:
        is_short_cluster = not flag.startswith("--") and "f" in flag
        if is_short_cluster or flag.split("=")[0] in FORCE_FLAGS:
            return f"force-push (`{flag}`) is not allowed; push normally and open a PR"
    if any(r.startswith("+") for r in refspecs):
        return "force-push (`+refspec`) is not allowed; push normally and open a PR"

    # Pushing with no refspec, or `HEAD`, pushes the current branch.
    destinations = [r.split(":")[-1] for r in refspecs] or ["HEAD"]
    for dest in destinations:
        if dest == "HEAD":
            dest = current_branch(cwd) or ""
        if dest in (PROTECTED_BRANCH, f"refs/heads/{PROTECTED_BRANCH}"):
            return f"pushing to `{PROTECTED_BRANCH}` is not allowed; push a branch and open a PR"
    return None


def check(command: str, cwd: str) -> str | None:
    """Return a reason to block `command`, or None to allow it."""
    if PIPE_TO_SHELL.search(command):
        return "piping curl/wget into a shell is not allowed; download and inspect first"
    for segment in SEGMENT_SPLIT.split(command):
        tokens = tokens_of(segment)
        if not tokens:
            continue
        program, args = PurePath(tokens[0]).name, tokens[1:]
        if program == "sudo":
            return "`sudo` is not allowed; ask the user to run privileged commands"
        reason = None
        if program == "rm":
            reason = check_rm(args)
        elif program == "git":
            reason = check_git(args, cwd)
        if reason:
            return reason
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
        command = str(event["tool_input"]["command"])
    except (ValueError, KeyError, TypeError):
        return 0  # fail open: a malformed event must not disable all Bash use
    reason = check(command, str(event.get("cwd") or "."))
    if reason:
        print(f"Blocked by .claude/hooks/guard_bash.py: {reason}.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
