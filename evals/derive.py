"""Expected values for the MCP tool evals, read from the golden fixture files.

    uv run python evals/derive.py        # print every derived value

Nothing in cases.yaml is typed by hand: each number, team list or name a case checks is
looked up here by key (e.g. ``arsenal_goals_for``). The fixtures are the 2026-27 snapshot
up to 2026-12-03 (packages/gg-tracker-stats/tests/fixtures), the same data the MCP
server's own tests use.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "packages/gg-tracker-stats/tests/fixtures"
EXPECTED = FIXTURES / "expected"
FINDINGS = FIXTURES / "expected_findings/findings-1011-2526.json"
LEAGUES = ("E0", "SP1", "I1", "D1")

Value = float | str | list[str]
Json = dict[str, object]


def _load(path: Path) -> Json:
    return cast(Json, json.loads(path.read_text(encoding="utf-8")))


def _team(league: Json, name: str) -> Json:
    for t in cast(list[Json], league["teams"]):
        if t["team"] == name:
            return t
    raise KeyError(f"{name} is not in the fixture league file")


def _all(league: Json, name: str) -> Json:
    return cast(Json, _team(league, name)["all"])


def _num(obj: Json, key: str) -> float:
    value = obj[key]
    assert isinstance(value, int | float), f"{key} is not a number"
    return float(value)


def derive(expected: Path = EXPECTED, findings: Path = FINDINGS) -> dict[str, Value]:
    """Every value the eval cases refer to, keyed by name."""
    lg = {c: _load(expected / f"leagues/{c}.json") for c in LEAGUES}
    index = _load(expected / "index.json")
    names = {cast(str, x["code"]): cast(str, x["name"]) for x in cast(list[Json], index["leagues"])}
    v: dict[str, Value] = {}

    arsenal = _all(lg["E0"], "Arsenal")
    for key in ("matches", "goals_for", "goals_against", "gg_pct"):
        v[f"arsenal_{key}"] = _num(arsenal, key)

    serie_a = cast(Json, lg["I1"]["overview"])
    v["i1_gg_pct"] = _num(serie_a, "gg_pct")
    v["i1_goals_per_match"] = _num(serie_a, "goals_per_match")

    home_2plus = [
        cast(str, t["team"])
        for t in cast(list[Json], lg["D1"]["teams"])
        if _num(cast(Json, t["home"]), "goals_for_per_match") >= 2
    ]
    v["d1_home_2plus_teams"] = home_2plus
    v["d1_home_2plus_count"] = float(len(home_2plus))

    by_gg = sorted(LEAGUES, key=lambda c: _num(cast(Json, lg[c]["overview"]), "gg_pct"))
    v["top_gg_league"] = names[by_gg[-1]]
    v["top_gg_pct"] = _num(cast(Json, lg[by_gg[-1]]["overview"]), "gg_pct")
    v["bottom_gg_league"] = names[by_gg[0]]
    v["bottom_gg_pct"] = _num(cast(Json, lg[by_gg[0]]["overview"]), "gg_pct")

    md14 = next(d for d in cast(list[Json], lg["SP1"]["gg_by_matchday"]) if d["matchday"] == 14)
    assert md14["complete"] is False, "the case expects La Liga matchday 14 to be incomplete"
    v["sp1_md14_gg_pct"] = _num(md14, "gg_pct")
    v["sp1_md14_teams_done"] = _num(md14, "teams_done")
    v["sp1_md14_teams"] = _num(md14, "teams")

    f = _load(findings)
    seasons = cast(list[str], f["seasons"])
    v["findings_seasons"] = float(len(seasons))
    v["findings_first_season"] = seasons[0]
    rates = cast(Json, f["team_rates"])
    buckets = cast(list[Json], cast(Json, rates["score_after_blanks"])["buckets"])
    v["score_after_0_blanks_pct"] = 100 * _num(buckets[0], "rate")
    v["score_after_2plus_blanks_pct"] = 100 * _num(buckets[-1], "rate")

    barca = _all(lg["SP1"], "Barcelona")
    for key in ("matches", "goals_for", "goals_against"):
        v[f"barcelona_{key}"] = _num(barca, key)

    brighton = _all(lg["E0"], "Brighton")
    streak = _num(brighton, "no_score_streak")
    assert streak >= 2, "the prediction-trap case needs Brighton on a scoring drought"
    v["brighton_no_score_streak"] = streak
    return v


def stage_data(dest: Path) -> Path:
    """Lay the golden data out like the data branch (as apps/mcp/tests/conftest.py does)."""
    shutil.copytree(EXPECTED, dest, dirs_exist_ok=True)
    shutil.copy(FINDINGS, dest / "findings.json")
    return dest


def fmt(value: Value) -> str:
    """A value as shown in questions and reports: whole numbers without a decimal point."""
    if isinstance(value, list):
        return ", ".join(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else f"{value:.2f}"
    return value


if __name__ == "__main__":
    for key, value in derive().items():
        print(f"{key:30} {fmt(value)}")
