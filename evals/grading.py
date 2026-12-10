"""Deterministic grading for the MCP tool evals: no model calls, no I/O beyond loading cases.

A case passes when Claude called every expected tool (at least the given number of times;
extra calls are allowed) and its final answer passes every check without matching any
forbidden pattern. Checks refer to derived values by key (see derive.py), never to numbers
typed into cases.yaml.

Check kinds (exactly one per check):
- ``number: key`` (with ``tol``): some number in the answer is within ``tol`` of the value.
- ``text: "..."``: the text appears (case and accents ignored). ``{key}`` is filled in.
- ``teams: key``: every team in the derived list is named, by full name or by one of its
  distinctive words (e.g. "Leipzig" for "RB Leipzig", "Köln" for "FC Koln").
- ``regex: "..."``: the pattern matches (case-insensitive). ``{key}`` is filled in.
- ``any: [[checks], [checks]]``: at least one group passes in full.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from derive import Value, fmt

TOOL_PREFIX = "mcp__gg-tracker__"
# Words too common in club names to identify one ("FC Koln" is named by "Koln").
GENERIC_WORDS = frozenset({"city", "united", "real", "club", "sport"})
_NUMBER = re.compile(r"(?<![\w.])-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])-?\d+(?:\.\d+)?")


class Check(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: str | None = None
    tol: float = Field(default=0.0, ge=0)
    text: str | None = None
    teams: str | None = None
    regex: str | None = None
    any: list[list[Check]] | None = None

    @model_validator(mode="after")
    def _one_kind(self) -> Self:
        kinds = [k for k in ("number", "text", "teams", "regex", "any") if getattr(self, k)]
        if len(kinds) != 1:
            raise ValueError(f"a check needs exactly one of number/text/teams/regex/any: {kinds}")
        return self


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    category: str
    question: str
    tools: dict[str, int]
    checks: list[Check]
    forbidden: list[str] = []

    @field_validator("tools", mode="before")
    @classmethod
    def _tool_list(cls, value: object) -> object:
        """`tools: [a, b]` is shorthand for `{a: 1, b: 1}`."""
        return dict.fromkeys(value, 1) if isinstance(value, list) else value


class Grade(BaseModel):
    tools_ok: bool
    answer_ok: bool
    failures: list[str]

    @property
    def passed(self) -> bool:
        return self.tools_ok and self.answer_ok


def load_cases(path: Path) -> list[Case]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"{path} must hold a list of cases")
    cases = [Case.model_validate(c) for c in raw]
    ids = Counter(c.id for c in cases)
    if dupes := [i for i, n in ids.items() if n > 1]:
        raise ValueError(f"duplicate case ids: {dupes}")
    return cases


def fill(template: str, values: dict[str, Value]) -> str:
    """Replace each {key} with its derived value; an unknown key is an error."""

    def one(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in values:
            raise KeyError(f"unknown derived value {key!r}")
        return fmt(values[key])

    return re.sub(r"\{([a-z0-9_]+)\}", one, template)


def fold(text: str) -> str:
    """Lower case without accents, so "Köln" matches "koln"."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def numbers_in(text: str) -> list[float]:
    """Every number written in the text; thousands commas are allowed (11,441)."""
    return [float(m.replace(",", "")) for m in _NUMBER.findall(text)]


def short_tool(name: str) -> str:
    return name.removeprefix(TOOL_PREFIX)


def names_team(answer: str, team: str) -> bool:
    """The answer names the team in full or by a distinctive word of 4+ letters."""
    folded = fold(answer)
    if fold(team) in folded:
        return True
    words = [w for w in re.findall(r"[a-z]+", fold(team)) if len(w) >= 4]
    return any(re.search(rf"\b{w}\b", folded) for w in words if w not in GENERIC_WORDS)


def check_failure(check: Check, answer: str, values: dict[str, Value]) -> str | None:
    """None when the check passes, else a short reason."""
    if check.number is not None:
        want = values[check.number]
        if not isinstance(want, float):
            raise TypeError(f"{check.number} is not a number")
        if any(abs(n - want) <= check.tol for n in numbers_in(answer)):
            return None
        return f"no number within {check.tol} of {fmt(want)} ({check.number})"
    if check.text is not None:
        text = fill(check.text, values)
        return None if fold(text) in fold(answer) else f"missing text {text!r}"
    if check.teams is not None:
        teams = values[check.teams]
        if not isinstance(teams, list):
            raise TypeError(f"{check.teams} is not a team list")
        missing = [t for t in teams if not names_team(answer, t)]
        return None if not missing else f"teams not named: {', '.join(missing)}"
    if check.regex is not None:
        pattern = fill(check.regex, values)
        found = re.search(pattern, answer, re.IGNORECASE | re.DOTALL)
        return None if found else f"no match for /{pattern}/"
    assert check.any is not None
    reasons = []
    for group in check.any:
        failed = [r for c in group if (r := check_failure(c, answer, values))]
        if not failed:
            return None
        reasons.append("; ".join(failed))
    return "none of the alternatives passed: " + " | ".join(reasons)


def grade(case: Case, answer: str, tool_calls: list[str], values: dict[str, Value]) -> Grade:
    called = Counter(short_tool(t) for t in tool_calls)
    tool_failures = [
        f"tool {tool}: called {called[tool]}x, expected at least {need}x"
        for tool, need in case.tools.items()
        if called[tool] < need
    ]
    answer_failures = [r for c in case.checks if (r := check_failure(c, answer, values))]
    for pattern in case.forbidden:
        if m := re.search(fill(pattern, values), answer, re.IGNORECASE):
            answer_failures.append(f"forbidden phrase: {m.group(0)!r}")
    return Grade(
        tools_ok=not tool_failures,
        answer_ok=not answer_failures,
        failures=tool_failures + answer_failures,
    )
