"""PreToolUse hook for Bash: block dangerous commands before they run.

Claude Code pipes the hook event as JSON on stdin. We read `tool_input.command`
and exit 2 with a reason on stderr to block the call; Claude sees that reason.

Blocks: sudo, rm -rf (any flag spelling), git force-push, git push to main,
and curl/wget piped into a shell.

The command line is split into simple commands with a small quote-aware scanner,
so text inside quotes and literal heredoc bodies (e.g. a PR description that
*mentions* `rm -rf`) is data, not a command. Code that bash would still run is
checked recursively: `$( … )` and backticks (also inside double quotes and
unquoted heredocs), `bash/sh/zsh/dash/ksh -c '…'` scripts and `eval` arguments.
If the scanner cannot parse a command (unbalanced quotes, unterminated heredoc),
we fall back to a coarse split that errs towards blocking.

Known limitation: scripts on disk, aliases, functions and other wrappers
(`xargs`, `env`, `find -exec`, …) are not analysed. This is a guardrail against
mistakes, not a sandbox.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from pathlib import PurePath

PROTECTED_BRANCH = "main"
FORCE_FLAGS = ("--force", "--force-with-lease", "--force-if-includes", "--mirror")
SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh"})
DOWNLOADERS = frozenset({"curl", "wget"})
MAX_DEPTH = 8  # nesting limit for substitutions / `bash -c` / eval

ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# Control operators, longest first. A newline also ends a simple command.
OPERATORS = ("&&", "||", ";;", "|&", ";", "|", "&", "\n", "(", ")")
HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|\\?([^\s;&|()<>'\"]+))")

# Coarse fallback, used only when the scanner can't parse the command.
LEGACY_SPLIT = re.compile(r"\|\||&&|[;|&\n()`]|\$\(")
LEGACY_PIPE_TO_SHELL = re.compile(r"\b(curl|wget)\b[^\n]*\|\s*(sudo\s+)?(ba|z|da|k)?sh\b")

Command = tuple[str, str]  # (simple command text, control operator that follows it)


class ParseError(ValueError):
    """The scanner could not make sense of the command line."""


# --- scanner -------------------------------------------------------------------


def _skip_quoted(s: str, i: int) -> int:
    """`s[i]` is a quote; return the index just past its closing quote."""
    quote, j = s[i], i + 1
    while j < len(s):
        if quote == '"' and s[j] == "\\":
            j += 2
            continue
        if s[j] == quote:
            return j + 1
        j += 1
    raise ParseError(f"unbalanced {quote}")


def _dollar_paren(s: str, i: int) -> tuple[str, int]:
    """`s[i:i+2]` is `$(`; return (body, index just past the matching `)`)."""
    depth, j = 1, i + 2
    while j < len(s):
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c in "'\"":
            j = _skip_quoted(s, j)
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return s[i + 2 : j], j + 1
        j += 1
    raise ParseError("unbalanced $(")


def _backtick(s: str, i: int) -> tuple[str, int]:
    """`s[i]` is a backtick; return (body, index just past the closing backtick)."""
    j = i + 1
    while j < len(s):
        if s[j] == "\\":
            j += 2
            continue
        if s[j] == "`":
            return s[i + 1 : j], j + 1
        j += 1
    raise ParseError("unbalanced backtick")


def _substitutions(text: str) -> list[str]:
    """Bodies of `$( … )` and backticks in text where quotes don't group (heredoc body)."""
    found: list[str] = []
    i = 0
    while i < len(text):
        if text[i] == "\\":
            i += 2
        elif text.startswith("$(", i):
            body, i = _dollar_paren(text, i)
            found.append(body)
        elif text[i] == "`":
            body, i = _backtick(text, i)
            found.append(body)
        else:
            i += 1
    return found


def _operator_at(s: str, i: int) -> str | None:
    """The control operator starting at `s[i]`, if any (longest match)."""
    return next((op for op in OPERATORS if s.startswith(op, i)), None)


def split_commands(command: str) -> tuple[list[Command], list[str]]:
    """Split a command line into simple commands, respecting quotes and heredocs.

    Returns the simple commands (each with the operator that follows it) and the
    bodies of command substitutions found along the way, which the caller checks
    as commands in their own right.
    """
    commands: list[Command] = []
    subs: list[str] = []
    pending: list[tuple[str, bool, bool]] = []  # heredocs: (delimiter, strip_tabs, expands)
    buf: list[str] = []
    s, i = command, 0

    def flush(op: str) -> None:
        commands.append(("".join(buf), op))
        buf.clear()

    while i < len(s):
        c = s[i]
        if c == "\\":
            buf.append(s[i : i + 2])
            i += 2
        elif c == "'":
            end = _skip_quoted(s, i)
            buf.append(s[i:end])
            i = end
        elif c == '"':
            end = _skip_quoted(s, i)
            subs.extend(_substitutions(s[i + 1 : end - 1]))
            buf.append(s[i:end])
            i = end
        elif s.startswith("$(", i):
            body, end = _dollar_paren(s, i)
            subs.append(body)
            buf.append(s[i:end])
            i = end
        elif c == "`":
            body, end = _backtick(s, i)
            subs.append(body)
            buf.append(s[i:end])
            i = end
        elif s.startswith("<<<", i):  # here-string: the word after it is data
            buf.append("<<<")
            i += 3
        elif (m := HEREDOC.match(s, i)) is not None:
            strip_tabs, single, double, bare = m.groups()
            if bare is not None:
                # `<<\EOF` quotes the delimiter, so the body is literal.
                delimiter, expands = bare, "\\" not in m[0]
            else:
                delimiter, expands = (single if single is not None else double), False
            pending.append((delimiter, bool(strip_tabs), expands))
            buf.append(m[0])
            i = m.end()
        elif c == "#" and (not buf or buf[-1][-1:].isspace()):  # comment to end of line
            while i < len(s) and s[i] != "\n":
                i += 1
        elif (op := _operator_at(s, i)) is not None:
            flush(op)
            i += len(op)
            if op == "\n" and pending:
                i = _read_heredocs(s, i, pending, subs)
        else:
            buf.append(c)
            i += 1

    if pending:
        raise ParseError("heredoc without a body")
    flush("")
    return commands, subs


def _read_heredocs(s: str, i: int, pending: list[tuple[str, bool, bool]], subs: list[str]) -> int:
    """Consume the bodies of `pending` heredocs starting at line `i`; return the new index."""
    for delimiter, strip_tabs, expands in pending:
        body: list[str] = []
        while True:
            if i >= len(s):
                raise ParseError(f"unterminated heredoc {delimiter!r}")
            end = s.find("\n", i)
            end = len(s) if end == -1 else end
            line = s[i:end]
            i = end + 1
            if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                break
            body.append(line)
        if expands:
            subs.extend(_substitutions("\n".join(body)))
    pending.clear()
    return min(i, len(s))


# --- rules ---------------------------------------------------------------------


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


def shell_script(args: list[str]) -> str | None:
    """The script of `sh -c SCRIPT` (any short-option cluster containing `c`), if any."""
    has_c = False
    for arg in args:
        if arg.startswith("-") and not arg.startswith("--"):
            has_c |= "c" in arg
        elif not arg.startswith("-"):
            return arg if has_c else None
    return None


def program_name(tokens: list[str]) -> str:
    return PurePath(tokens[0]).name if tokens else ""


def check(command: str, cwd: str, depth: int = 0) -> str | None:
    """Return a reason to block `command`, or None to allow it."""
    if depth > MAX_DEPTH:
        return "command is nested too deeply to check; simplify it"
    try:
        commands, subs = split_commands(command)
    except ParseError:
        if LEGACY_PIPE_TO_SHELL.search(command):
            return "piping curl/wget into a shell is not allowed; download and inspect first"
        commands, subs = [(seg, "") for seg in LEGACY_SPLIT.split(command)], []

    for sub in subs:
        if reason := check(sub, cwd, depth + 1):
            return reason

    downloading = False  # a curl/wget earlier in the current pipeline
    for text, op in commands:
        tokens = tokens_of(text)
        program, args = program_name(tokens), tokens[1:]
        target = program_name(args) if program == "sudo" else program
        if downloading and target in SHELLS:
            return "piping curl/wget into a shell is not allowed; download and inspect first"
        downloading = op in ("|", "|&") and (downloading or program in DOWNLOADERS)
        if not tokens:
            continue
        if program == "sudo":
            return "`sudo` is not allowed; ask the user to run privileged commands"
        reason = None
        if program == "rm":
            reason = check_rm(args)
        elif program == "git":
            reason = check_git(args, cwd)
        elif program in SHELLS and (script := shell_script(args)) is not None:
            reason = check(script, cwd, depth + 1)
        elif program == "eval":
            reason = check(" ".join(args), cwd, depth + 1)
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
