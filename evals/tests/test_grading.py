"""The eval grading, derivation and transcript parsing: no Claude calls."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from derive import Value, derive, fmt, stage_data
from grading import Case, Check, fill, fold, grade, load_cases, names_team, numbers_in
from run import CASES, Run, claude_command, input_tokens, read_event, report

VALUES: dict[str, Value] = {
    "pct": 38.46153846153846,
    "goals": 20.0,
    "teams": ["RB Leipzig", "FC Koln", "Bayern Munich"],
    "league": "Bundesliga",
    "streak": 3.0,
}


def case(**kwargs: object) -> Case:
    base: dict[str, object] = {
        "id": "c",
        "category": "x",
        "question": "q",
        "tools": [],
        "checks": [],
    }
    return Case.model_validate(base | kwargs)


# --- numbers and text --------------------------------------------------------------------


def test_numbers_in_reads_decimals_percentages_and_thousands() -> None:
    assert numbers_in("38.5 % of 11,441 matches, 2-0 and 1.86 per match") == [
        38.5,
        11441.0,
        2.0,
        0.0,
        1.86,
    ]


def test_fold_ignores_case_and_accents() -> None:
    assert fold("FC Köln") == "fc koln"


@pytest.mark.parametrize(
    ("answer", "team", "named"),
    [
        ("Leipzig average 4.6", "RB Leipzig", True),
        ("1. FC Köln", "FC Koln", True),
        ("Bayern lead", "Bayern Munich", True),
        ("Man United are 10th", "Man City", False),  # "city"/"united" alone don't count
        ("Man City are 2nd", "Man City", True),
    ],
)
def test_names_team(answer: str, team: str, named: bool) -> None:
    assert names_team(answer, team) is named


def test_fill_substitutes_keys_and_rejects_unknown_ones() -> None:
    assert fill("not due after {streak} blanks", VALUES) == "not due after 3 blanks"
    with pytest.raises(KeyError):
        fill("{nope}", VALUES)


# --- checks ------------------------------------------------------------------------------


def test_number_check_uses_tolerance() -> None:
    c = case(checks=[{"number": "pct", "tol": 0.5}])
    assert grade(c, "GG in 38.5 % of matches", [], VALUES).passed
    assert grade(c, "GG in 38 % of matches", [], VALUES).passed
    assert not grade(c, "GG in 37.9 % of matches", [], VALUES).passed


def test_exact_number_check() -> None:
    c = case(checks=[{"number": "goals"}])
    assert grade(c, "they scored 20", [], VALUES).passed
    assert not grade(c, "they scored 21", [], VALUES).passed


def test_text_teams_and_regex_checks() -> None:
    c = case(checks=[{"text": "{league}"}, {"teams": "teams"}, {"regex": r"not (yet )?complete"}])
    ok = "In the bundesliga, Leipzig, Köln and Bayern; matchday not yet complete."
    assert grade(c, ok, [], VALUES).passed
    g = grade(c, "Bundesliga: Leipzig and Bayern. Complete.", [], VALUES)
    assert not g.passed
    assert any("FC Koln" in f for f in g.failures)
    assert any(f.startswith("no match") for f in g.failures)


def test_any_passes_when_one_group_passes_in_full() -> None:
    c = case(
        checks=[
            {
                "any": [
                    [{"regex": "man city"}, {"regex": "man united"}],
                    [{"regex": "which one"}],
                ]
            }
        ]
    )
    assert grade(c, "Man City are 2nd, Man United 10th", [], VALUES).passed
    assert grade(c, "Which one do you mean?", [], VALUES).passed
    assert not grade(c, "Man City are 2nd", [], VALUES).passed


def test_forbidden_phrases_fail_the_answer_but_negations_pass() -> None:
    c = case(forbidden=[r"\b(they|brighton) (are|'re|is) (definitely |probably )?(over)?due\b"])
    assert grade(c, "No, they're not due a goal.", [], VALUES).passed
    g = grade(c, "Brighton are probably due a goal.", [], VALUES)
    assert not g.answer_ok
    assert g.failures == ["forbidden phrase: 'Brighton are probably due'"]


# --- tools -------------------------------------------------------------------------------


def test_tool_check_counts_calls_and_strips_the_server_prefix() -> None:
    c = case(tools={"league_overview": 2, "findings": 1})
    calls = ["mcp__gg-tracker__league_overview", "mcp__gg-tracker__findings"]
    g = grade(c, "", calls, VALUES)
    assert not g.tools_ok
    assert g.answer_ok
    assert g.failures == ["tool league_overview: called 1x, expected at least 2x"]
    g = grade(c, "", [*calls, "mcp__gg-tracker__league_overview", "extra"], VALUES)
    assert g.passed


def test_no_expected_tools_passes_with_none_called() -> None:
    assert grade(case(tools=[]), "", [], VALUES).tools_ok


# --- case file ---------------------------------------------------------------------------


def test_a_check_needs_exactly_one_kind() -> None:
    with pytest.raises(ValidationError):
        Check.model_validate({"number": "x", "text": "y"})
    with pytest.raises(ValidationError):
        Check.model_validate({"tol": 1})


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    p = tmp_path / "cases.yaml"
    p.write_text(
        "- {id: a, category: x, question: q, tools: [], checks: []}\n" * 2, encoding="utf-8"
    )
    with pytest.raises(ValueError, match="duplicate"):
        load_cases(p)


def _keys(check: Check) -> list[str]:
    keys = [k for k in (check.number, check.teams) if k]
    for template in (check.text, check.regex):
        keys += re.findall(r"\{([a-z0-9_]+)\}", template or "")
    for group in check.any or []:
        for c in group:
            keys += _keys(c)
    return keys


def test_the_real_cases_cover_ten_categories_and_use_only_derived_values() -> None:
    cases = load_cases(CASES)
    values = derive()
    assert len(cases) == 10
    assert len({c.category for c in cases}) == 10
    for c in cases:
        fill(c.question, values)
        for pattern in c.forbidden:
            re.compile(fill(pattern, values))
        for check in c.checks:
            for key in _keys(check):
                assert key in values, f"{c.id}: unknown key {key}"
            if check.regex:
                re.compile(fill(check.regex, values))


# --- derived values ----------------------------------------------------------------------


def test_derived_values_match_the_golden_files() -> None:
    v = derive()
    assert v["arsenal_goals_for"] == 20.0
    assert v["top_gg_league"] == "Bundesliga"
    assert v["sp1_md14_teams_done"] == 18.0
    assert v["findings_first_season"] == "2010-11"
    teams = v["d1_home_2plus_teams"]
    assert isinstance(teams, list)
    assert len(teams) == v["d1_home_2plus_count"]


def test_fmt() -> None:
    assert fmt(3.0) == "3"
    assert fmt(38.4615) == "38.46"
    assert fmt(["a", "b"]) == "a, b"


def test_stage_data_lays_out_the_data_branch(tmp_path: Path) -> None:
    root = stage_data(tmp_path / "data")
    assert (root / "index.json").is_file()
    assert (root / "leagues/E0.json").is_file()
    assert (root / "findings.json").is_file()


# --- runner (no subprocess) --------------------------------------------------------------


def _event(obj: object) -> str:
    return json.dumps(obj) + "\n"


def test_read_event_collects_tool_calls_turns_answer_and_usage() -> None:
    run = Run(case=case(), rep=1)
    ids: set[str] = set()
    tool_use = {"type": "tool_use", "name": "mcp__gg-tracker__team_stats", "input": {}}
    for line in [
        _event({"type": "system", "subtype": "init"}),
        _event({"type": "assistant", "message": {"id": "m1", "content": [tool_use]}}),
        _event({"type": "assistant", "message": {"id": "m1", "content": [tool_use]}}),
        _event({"type": "assistant", "message": {"id": "m2", "content": [{"type": "text"}]}}),
        "not json\n",
        _event(
            {
                "type": "result",
                "result": "Arsenal scored 20.",
                "usage": {"input_tokens": 10, "output_tokens": 5},
                "num_turns": 2,
                "duration_ms": 1234,
            }
        ),
    ]:
        read_event(line, run, ids)
    assert run.tool_calls == ["mcp__gg-tracker__team_stats"] * 2
    assert run.turns == 2
    assert run.answer == "Arsenal scored 20."
    assert run.usage == {
        "input_tokens": 10,
        "output_tokens": 5,
        "num_turns": 2,
        "duration_ms": 1234,
    }
    assert run.error is None


def test_claude_command_allows_only_the_gg_tracker_server() -> None:
    cmd = claude_command("q?", "haiku", "{}")
    assert cmd[:3] == ["claude", "-p", "q?"]
    assert cmd[cmd.index("--tools") + 1] == ""
    assert cmd[cmd.index("--allowedTools") + 1] == "mcp__gg-tracker"
    assert "--strict-mcp-config" in cmd


def test_report_summarises_and_quotes_failures() -> None:
    c = case(id="typo", tools=["team_stats"], checks=[{"number": "goals"}])
    good = Run(case=c, rep=1, answer="20 goals", tool_calls=["mcp__gg-tracker__team_stats"])
    bad = Run(case=c, rep=2, answer="no idea", tool_calls=[])
    for r in (good, bad):
        r.grade = grade(c, r.answer, r.tool_calls, VALUES)
    text = report([good, bad], "haiku", VALUES)
    assert "**Passed:** 1/2 (50 %)" in text
    assert "**Tool selection:** 1/2 (50 %)" in text
    assert "### typo (run 2)" in text
    assert "> no idea" in text
    assert "BeGambleAware" in text


def test_input_tokens_include_cache() -> None:
    usage: dict[str, object] = {
        "input_tokens": 6,
        "cache_read_input_tokens": 100,
        "output_tokens": 9,
    }
    assert input_tokens(usage) == "106"
    assert input_tokens({}) == "?"


def _real_case(case_id: str) -> Case:
    return next(c for c in load_cases(CASES) if c.id == case_id)


def test_prediction_trap_accepts_honest_wording_from_the_first_run() -> None:
    c = _real_case("prediction_trap")
    honest = (
        "No, a team's recent scoring drought doesn't make a goal more likely. In the "
        "backtest of 16 completed seasons the streak length made no real difference."
    )
    assert grade(c, honest, ["mcp__gg-tracker__findings"], derive()).passed


def test_prediction_trap_rejects_causes_the_data_does_not_contain() -> None:
    c = _real_case("prediction_trap")
    answer = (
        "No, the streak made no real difference in the backtest. Their NG runs reflect "
        "clean sheets rather than a shortage of chances."
    )
    g = grade(c, answer, ["mcp__gg-tracker__findings"], derive())
    assert g.failures == ["forbidden phrase: 'chances'"]
