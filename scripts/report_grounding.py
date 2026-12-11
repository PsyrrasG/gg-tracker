"""Check that a weekly report says only what the data says (ADR-0013).

    uv run python scripts/report_grounding.py REPORT.md --facts facts.json \\
        [--tool-outputs tool_outputs.json] [--summary FILE]

Fails (exit 1) and lists every problem when:

- a number in the report matches no value in facts.json or in the recorded gg-tracker
  tool outputs (a value may be rounded: 50.8 can be written 50.8 or 51);
- a **bold** name is not a team of that section's league (or a league name), or a
  `## heading` is not a league in the data;
- a link goes anywhere but gg-tracker's site, the findings page, BeGambleAware or
  football-data.co.uk;
- it predicts, tips or explains (words like "due", "will score", "odds", "injuries");
- it mentions runs, streaks or droughts without linking the findings page;
- it breaks the format: a one-line `#` headline, one `##` section per league with at
  most four bullets and about 80 words, and RG_LINE as the last line.

Team names are checked only where the report puts them in bold, as the skill requires;
a plain-text name can't be told from ordinary words reliably. The owner still reviews
every report in its pull request.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from weekly_facts import FINDINGS_URL, SITE, FactsFile

RG_LINE: Final = (
    "*Descriptive statistics, not betting advice: past results and runs don't tell you "
    "what happens next. If you gamble, only stake what you can afford to lose. Support: "
    "[BeGambleAware](https://www.begambleaware.org/). Data: "
    "[football-data.co.uk](https://www.football-data.co.uk/).*"
)
"""The report's last line, word for word. SKILL.md repeats it (a test keeps them equal)."""

MAX_BULLETS: Final = 4
MAX_SECTION_WORDS: Final = 110
"""About 80 words a league, with room for names and numbers."""
TOLERANCE: Final = 0.05
"""A decimal in the report may differ from the data by this much (rounding)."""

ALLOWED_LINK_PREFIXES: Final = (
    SITE,
    "https://www.begambleaware.org/",
    "https://www.football-data.co.uk/",
)

FORBIDDEN: Final = (
    r"\bdue\b",
    r"\bwill (?:score|win|lose|draw|keep|concede|end|continue|extend|break|stop)\b",
    r"\b(?:bets?|tips?|odds|accas?|accumulators?|bankers?|stakes?)\b",
    r"\bpredict\w*",
    r"\b(?:likely|unlikely|probabl[ey]|expect(?:ed|s)? to|bound to|set to)\b",
    r"\bshould (?:score|win|keep|concede|bounce)\b",
    r"\b(?:chances|xg|injur\w*|momentum|confidence|morale|fatigue|suspen\w*)\b",
    r"\bnext (?:match|game|fixture|week)\b",
)
RUN_WORDS: Final = re.compile(r"\b(?:runs?|streaks?|droughts?)\b", re.IGNORECASE)

_NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")
_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]*)\)")
_BARE_URL = re.compile(r"https?://\S+")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LABELS: Final = re.compile(r"\b(?:over|under)[ -]2\.5\b", re.IGNORECASE)
"""Names of statistics, not figures: "over 2.5 goals" is the over25_pct measure."""


@dataclass
class Section:
    heading: str
    lines: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Grounding:
    numbers: frozenset[float]
    teams: dict[str, frozenset[str]]
    """Team names by league name."""


def _values(node: object) -> Iterable[float]:
    """Every number in a JSON value, with dates split into year, month and day."""
    if isinstance(node, bool):
        return
    if isinstance(node, int | float):
        yield abs(float(node))
    elif isinstance(node, str):
        if _DATE.match(node):
            yield from (float(part) for part in node.split("-"))
        elif re.fullmatch(r"\d{4}-W\d{2}", node):  # the ISO week
            yield from (float(part) for part in node.split("-W"))
    elif isinstance(node, dict):
        for value in node.values():
            yield from _values(value)
    elif isinstance(node, list):
        for value in node:
            yield from _values(value)


def _numbers_in_text(text: str) -> Iterable[float]:
    for match in _NUMBER.finditer(text):
        yield float(match.group())


def grounding(facts_json: object, tool_outputs: Sequence[str]) -> Grounding:
    facts = FactsFile.model_validate(facts_json)
    numbers = set(_values(facts_json))
    for output in tool_outputs:
        numbers.update(_numbers_in_text(output))
    teams = {league.name: frozenset(league.teams) for league in facts.leagues}
    return Grounding(numbers=frozenset(numbers), teams=teams)


def is_grounded(token: str, numbers: frozenset[float]) -> bool:
    value = float(token)
    if "." in token:
        return any(abs(n - value) <= TOLERANCE + 1e-9 for n in numbers)
    # A whole number may be a value rounded to the nearest whole (50.8 -> 51).
    return any(abs(n - value) < 0.5 + 1e-9 if n != int(n) else n == value for n in numbers)


def _strip_links(text: str) -> str:
    return _BARE_URL.sub(" ", _LINK.sub(lambda m: m.group(1), text))


def split(report: str) -> tuple[str | None, list[Section], list[str]]:
    """The headline, the ## sections, and the lines before the first section."""
    headline: str | None = None
    sections: list[Section] = []
    stray: list[str] = []
    for line in report.splitlines():
        if line.startswith("## "):
            sections.append(Section(heading=line[3:].strip()))
        elif line.startswith("# ") and headline is None and not sections and not stray:
            headline = line[2:].strip()
        elif sections:
            sections[-1].lines.append(line)
        elif line.strip():
            stray.append(line)
    return headline, sections, stray


def check(report: str, ground: Grounding) -> list[str]:
    problems: list[str] = []
    lines = report.strip().splitlines()
    if not lines or lines[-1].strip() != RG_LINE:
        problems.append("format: the last line must be the responsible-gambling line (RG_LINE)")
    body = "\n".join(line for line in lines if line.strip() != RG_LINE)

    headline, sections, stray = split(body)
    if headline is None:
        problems.append("format: the report must start with a one-line '# ' headline")
    if stray:
        problems.append(f"format: text between the headline and the first section: {stray[0]!r}")
    headings = [s.heading for s in sections]
    for name in ground.teams:
        if headings.count(name) != 1:
            problems.append(f"format: needs exactly one '## {name}' section")
    for section in sections:
        if section.heading not in ground.teams:
            problems.append(f"name: '## {section.heading}' is not a league in the data")
        bullets = [line for line in section.lines if line.lstrip().startswith(("- ", "* "))]
        if len(bullets) > MAX_BULLETS:
            problems.append(
                f"format: {section.heading} has {len(bullets)} bullets (max {MAX_BULLETS})"
            )
        words = len(_strip_links(" ".join(section.lines)).split())
        if words > MAX_SECTION_WORDS:
            problems.append(
                f"format: {section.heading} has {words} words (max {MAX_SECTION_WORDS})"
            )

    # Names in bold: a team of the section's league, or a league.
    leagues = set(ground.teams)
    every_team = frozenset().union(*ground.teams.values()) if ground.teams else frozenset()
    scopes = [(headline or "", every_team)] + [
        ("\n".join(s.lines), ground.teams.get(s.heading, frozenset())) for s in sections
    ]
    for text, teams in scopes:
        for name in _BOLD.findall(text):
            if name not in teams and name not in leagues:
                problems.append(f"name: **{name}** is not a team in that league's data")

    for _, url in _LINK.findall(body):
        if not url.startswith(ALLOWED_LINK_PREFIXES):
            problems.append(f"link: {url} is not an allowed link")
    for url in _BARE_URL.findall(_LINK.sub(" ", body)):
        if not url.startswith(ALLOWED_LINK_PREFIXES):
            problems.append(f"link: {url} is not an allowed link")

    prose = _strip_links(body)
    for pattern in FORBIDDEN:
        for match in re.finditer(pattern, prose, re.IGNORECASE):
            problems.append(
                f"wording: '{match.group()}' (descriptive only: no predictions, tips or causes)"
            )
    if RUN_WORDS.search(prose) and FINDINGS_URL not in body:
        problems.append(
            f"findings: runs or droughts are mentioned without a link to {FINDINGS_URL}"
        )

    # A team's name may hold digits; they are checked as names, not numbers.
    for team in sorted(every_team, key=len, reverse=True):
        prose = prose.replace(team, " ")
    prose = LABELS.sub(" ", prose)
    for token in _NUMBER.findall(prose):
        if not is_grounded(token, ground.numbers):
            problems.append(f"number: {token} matches no value in facts.json or the tool outputs")
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("report", type=Path)
    parser.add_argument("--facts", type=Path, required=True)
    parser.add_argument("--tool-outputs", type=Path, help="JSON list from agent_run.py")
    parser.add_argument("--summary", type=Path, help="append a Markdown summary to this file")
    args = parser.parse_args(argv)

    outputs: list[str] = []
    if args.tool_outputs and args.tool_outputs.exists():
        recorded = json.loads(args.tool_outputs.read_text(encoding="utf-8"))
        outputs = [str(item.get("output", "")) for item in recorded if isinstance(item, dict)]
    ground = grounding(json.loads(args.facts.read_text(encoding="utf-8")), outputs)
    problems = check(args.report.read_text(encoding="utf-8"), ground)

    if problems:
        text = f"Grounding check failed: {len(problems)} problem(s)\n" + "".join(
            f"- {problem}\n" for problem in problems
        )
    else:
        text = "Grounding check passed: every number, name and link is in the data.\n"
    print(text, end="", file=sys.stderr if problems else sys.stdout)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as out:
            out.write(f"### Grounding\n\n{text}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
