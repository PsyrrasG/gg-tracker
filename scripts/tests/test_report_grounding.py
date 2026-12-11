"""Tests for scripts/report_grounding.py: numbers, names, links and wording of a report."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from report_grounding import RG_LINE, Grounding, check, grounding, is_grounded, main

FIXTURES = Path(__file__).parent / "fixtures" / "weekly"
FACTS = FIXTURES / "facts.json"
REPORT = FIXTURES / "report.md"
SKILL = Path(__file__).resolve().parents[2] / ".claude" / "skills" / "weekly-report" / "SKILL.md"


@pytest.fixture(scope="module")
def ground() -> Grounding:
    return grounding(json.loads(FACTS.read_text(encoding="utf-8")), [])


@pytest.fixture(scope="module")
def report() -> str:
    return REPORT.read_text(encoding="utf-8")


def test_the_fixture_report_is_grounded(report: str, ground: Grounding) -> None:
    assert check(report, ground) == []


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        # Numbers
        ("from 48.2 to 50.8", "from 48.2 to 52.3", "number: 52.3"),
        ("9 new results. GG %", "11 new results. GG %", None),  # 11 is in the data elsewhere
        ("an NG run of 9", "an NG run of 999", "number: 999"),
        # Names
        ("**Como**", "**Barcelona**", "name: **Barcelona**"),
        ("**Mainz**", "**Mainz 05 FC**", "name: **Mainz 05 FC**"),
        ("## Serie A", "## Serie B", "name: '## Serie B'"),
        # Wording
        ("haven't scored in 3.", "are due a goal.", "wording: 'due'"),
        ("**Fulham** are on", "**Fulham** will score again, on", "wording: 'will score'"),
        (
            "goals per match 2.94.",
            "goals per match 2.94, likely because of injuries.",
            "wording: 'likely'",
        ),
        ("goals per match 3.08.", "goals per match 3.08. Odds look long.", "wording: 'Odds'"),
        (
            "goals per match 3.08.",
            "goals per match 3.08 before the next match.",
            "wording: 'next match'",
        ),
        # Links
        (
            "https://psyrrasg.github.io/gg-tracker/#/findings",
            "https://example.com/x",
            "link: https://example.com/x",
        ),
        # Format
        ("## Bundesliga", "## Premier League", "format: needs exactly one '## Premier League'"),
        (
            "- Matchday 13 is complete at 20.0 % GG.",
            "- a\n- b\n- c\n- d",
            "format: Serie A has 6 bullets",
        ),
        ("# Week 50: 51", "Week 50: 51", "format: the report must start"),
    ],
)
def test_each_kind_of_problem_is_reported(
    report: str, ground: Grounding, old: str, new: str, expected: str | None
) -> None:
    assert report.count(old) >= 1, old
    problems = check(report.replace(old, new, 1), ground)
    if expected is None:
        assert problems == []
    else:
        assert any(p.startswith(expected) for p in problems), problems


def test_runs_need_the_findings_link(report: str, ground: Grounding) -> None:
    without = report.replace(
        "- Runs describe the past only: see the [findings page]"
        "(https://psyrrasg.github.io/gg-tracker/#/findings).\n",
        "",
    )
    assert any(p.startswith("findings:") for p in check(without, ground))


def test_the_rg_line_must_close_the_report(report: str, ground: Grounding) -> None:
    assert any(
        p.startswith("format: the last line") for p in check(report.replace(RG_LINE, ""), ground)
    )
    moved = report.replace(RG_LINE, "") + "\nOne more line.\n"
    assert any(p.startswith("format: the last line") for p in check(RG_LINE + "\n" + moved, ground))


def test_words_per_section_are_capped(report: str, ground: Grounding) -> None:
    long = report.replace("- Matchday 13 is complete at 20.0 % GG.", "- " + "word " * 120)
    assert any(p.startswith("format: Serie A has") and "words" in p for p in check(long, ground))


def test_lists_every_unmatched_number(report: str, ground: Grounding) -> None:
    bad = report.replace("from 48.2 to 50.8", "from 48.7 to 52.3")
    numbers = [p for p in check(bad, ground) if p.startswith("number:")]
    assert len(numbers) == 2


def test_tool_outputs_ground_numbers(report: str) -> None:
    facts = json.loads(FACTS.read_text(encoding="utf-8"))
    extra = report.replace(
        "goals per match up to 3.46.", "goals per match up to 3.46; 444.4 shots."
    )
    assert any("444.4" in p for p in check(extra, grounding(facts, [])))
    assert check(extra, grounding(facts, ['{"shots": 444.4}'])) == []


def test_digits_in_team_names_are_not_numbers() -> None:
    ground = Grounding(numbers=frozenset({1.0}), teams={"Bundesliga": frozenset({"Mainz 05"})})
    report = "# Week\n\n## Bundesliga\n\n- **Mainz 05** won 1 match.\n\n" + RG_LINE + "\n"
    assert check(report, ground) == []


@pytest.mark.parametrize(
    ("token", "numbers", "ok"),
    [
        ("50.8", {50.8}, True),
        ("50.8", {50.84}, True),  # within the rounding tolerance
        ("50.9", {50.8}, False),
        ("51", {50.8}, True),  # rounded to a whole number
        ("52", {50.8}, False),
        ("3", {3.0}, True),
        ("3", {2.0, 4.0}, False),  # whole numbers in the data must match exactly
    ],
)
def test_is_grounded(token: str, numbers: set[float], ok: bool) -> None:
    assert is_grounded(token, frozenset(numbers)) is ok


def test_skill_repeats_the_rg_line_word_for_word() -> None:
    assert RG_LINE in SKILL.read_text(encoding="utf-8")


def test_main_exit_codes_and_summary(
    tmp_path: Path, report: str, capsys: pytest.CaptureFixture[str]
) -> None:
    summary = tmp_path / "summary.md"
    assert main([str(REPORT), "--facts", str(FACTS), "--summary", str(summary)]) == 0
    assert "passed" in summary.read_text(encoding="utf-8")
    bad = tmp_path / "bad.md"
    bad.write_text(report.replace("50.8", "52.3"), encoding="utf-8")
    assert main([str(bad), "--facts", str(FACTS)]) == 1
    assert "number: 52.3" in capsys.readouterr().err


def test_saying_no_runs_changed_still_needs_the_findings_link(ground: Grounding) -> None:
    """The first real dry run (2026-12-11) wrote "no runs or droughts changed" without it."""
    sections = "".join(
        f"## {name}\n\n- No new results.{' No runs or droughts changed.' if i == 0 else ''}\n\n"
        for i, name in enumerate(ground.teams)
    )
    report = f"# No new results\n\n{sections}{RG_LINE}\n"
    assert [p for p in check(report, ground) if p.startswith("findings:")]
    linked = report.replace(
        "changed.",
        "changed. See the [findings page](https://psyrrasg.github.io/gg-tracker/#/findings).",
        1,
    )
    assert check(linked, ground) == []


def test_over_2_5_is_a_label_not_a_number(report: str, ground: Grounding) -> None:
    """The third dry run (2026-12-11) wrote "over 2.5 goals 48.6%": 2.5 names the measure."""
    labelled = report.replace(
        "goals per match held at 2.75.", "goals per match held at 2.75, over 2.5 goals 48.5%."
    )
    assert check(labelled, ground) == []
    # Only as the label: a bare 2.5 is still a number to check.
    assert any(
        p.startswith("number: 2.5")
        for p in check(report.replace("held at 2.75", "held at 2.5"), ground)
    )
