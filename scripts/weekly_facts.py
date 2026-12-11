"""Facts for the weekly report: what changed between two snapshots of the data (ADR-0013).

    uv run python scripts/weekly_facts.py --data DATA_CHECKOUT --out FACTS_JSON \\
        [--now 2026-12-15T07:43:00Z] [--github-output FILE]

DATA_CHECKOUT is a checkout of the `data` branch with its full history. The latest
commit is compared with the newest commit at least six days older than --now. If there
is none (the branch is younger than that), the oldest commit is used and the facts say
so (`window.fallback`).

Everything here is deterministic and descriptive: counts, runs that started, ended or
went on, droughts, and the change in league averages. Nothing in facts.json says what
will happen next. The weekly-report skill writes the report from it, and
scripts/report_grounding.py checks the report's numbers and names against it.

Match data comes from football-data.co.uk (https://www.football-data.co.uk/).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from gg_tracker_stats.export import (
    SCHEMA_VERSION,
    IndexFile,
    LeagueFile,
    MatchesFile,
    MatchRecord,
    TeamStats,
    VenueStats,
)
from gg_tracker_stats.models import League
from gg_tracker_stats.stats.team import Outcome

FACTS_VERSION: Final = 1
MIN_AGE: Final = dt.timedelta(days=6)
"""The previous snapshot is the newest one at least this old: "about a week earlier"."""
RUN_MIN: Final = 3
"""Runs shorter than this are left out (a run of 1 or 2 is ordinary)."""
DROUGHT_MIN: Final = 3
"""Scoring or conceding droughts shorter than this are left out."""
SITE: Final = "https://psyrrasg.github.io/gg-tracker/"
FINDINGS_URL: Final = SITE + "#/findings"
CREDIT: Final = "Match data comes from football-data.co.uk (https://www.football-data.co.uk/)."


class FactsError(Exception):
    """The facts can't be built. The message says why."""


# --- facts.json ------------------------------------------------------------------------


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SnapshotRef(_Model):
    commit: str = Field(description="Commit of the data branch, 12 characters.")
    committed_at: AwareDatetime
    generated_at: AwareDatetime = Field(description="When the data in it was built.")


class Window(_Model):
    current: SnapshotRef
    previous: SnapshotRef
    fallback: bool = Field(
        description="True when no snapshot was at least six days old, so the oldest one "
        "was used: the window is shorter than a week."
    )


class Change(_Model):
    """A league figure in both snapshots. `previous` and `change` are None for a new season."""

    previous: float | None
    current: float
    change: float | None


class Result(_Model):
    date: dt.date
    matchday: int
    home: str
    away: str
    home_goals: int
    away_goals: int
    gg: bool


class RunChange(_Model):
    """A team's current GG/NG run (all matches) after this week's results.

    extended: the run that was going on a week ago continued. started: the run began this
    week; `ended_kind` and `ended_length` describe the run it replaced, if any."""

    team: str
    status: Literal["extended", "started"]
    kind: Outcome
    length: int
    previous_length: int | None = None
    ended_kind: Outcome | None = None
    ended_length: int | None = None


class Drought(_Model):
    """Consecutive matches without scoring (no_score) or without conceding (no_concede).

    ongoing: still going, `length` now, `previous_length` a week ago. ended: a drought of
    `previous_length` matches ended this week; `length` is the streak now (usually 0)."""

    team: str
    kind: Literal["no_score", "no_concede"]
    status: Literal["ongoing", "ended"]
    length: int
    previous_length: int


class MatchdayFacts(_Model):
    matchday: int
    matches: int
    gg: int
    gg_pct: float
    teams_done: int
    teams: int
    complete: bool


class LeagueFacts(_Model):
    code: str
    name: str
    url: str
    results_through: dt.date
    previous_results_through: dt.date | None
    matches_played: int
    previous_matches_played: int | None
    new_results: int = Field(description="matches_played - previous_matches_played.")
    results_listed: bool = Field(
        description="False when the new results couldn't be identified one by one (the "
        "previous snapshot had no matches file and the per-team counts didn't add up): "
        "`results` is then empty, but `new_results` is still exact."
    )
    results: list[Result] = Field(description="This week's new results, oldest first.")
    gg_pct: Change
    goals_per_match: Change
    over25_pct: Change
    runs: list[RunChange]
    droughts: list[Drought]
    matchdays: list[MatchdayFacts] = Field(description="Matchdays with a new result.")
    teams: list[str] = Field(description="Every team in the league, as the data names them.")


class Thresholds(_Model):
    run_min: int = RUN_MIN
    drought_min: int = DROUGHT_MIN


class Links(_Model):
    site: str = SITE
    findings: str = FINDINGS_URL


class FactsFile(_Model):
    """facts.json: what changed in the data over about a week. Descriptive only."""

    schema_version: Literal[1] = FACTS_VERSION
    week: Annotated[str, Field(pattern=r"^\d{4}-W\d{2}$")]
    season: str
    window: Window
    thresholds: Thresholds = Thresholds()
    links: Links = Links()
    credit: str = CREDIT
    new_results: int = Field(description="New results in all leagues together.")
    leagues: list[LeagueFacts]


# --- Snapshots --------------------------------------------------------------------------


@dataclass(frozen=True)
class Commit:
    sha: str
    when: dt.datetime


@dataclass(frozen=True)
class Snapshot:
    index: IndexFile
    leagues: dict[str, LeagueFile]
    matches: dict[str, MatchesFile | None]
    """None where the snapshot has no matches file (the first data commits had none)."""


Reader = Callable[[str], bytes | None]
"""Reads one file of a snapshot by its path relative to index.json; None if it's missing."""


def _parse[M: BaseModel](model: type[M], raw: bytes | None, what: str) -> M:
    if raw is None:
        raise FactsError(f"{what} is missing")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise FactsError(f"{what} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise FactsError(f"{what}: expected schema_version {SCHEMA_VERSION}")
    # Tolerant reader (ADR-0005, amendment 2): ignore fields this version doesn't know.
    return model.model_validate(data, extra="ignore")


def read_snapshot(read: Reader) -> Snapshot:
    index = _parse(IndexFile, read("index.json"), "index.json")
    leagues: dict[str, LeagueFile] = {}
    matches: dict[str, MatchesFile | None] = {}
    for entry in index.leagues:
        # Paths come from the League enum, never from the data.
        code = League(entry.code).value
        leagues[code] = _parse(LeagueFile, read(f"leagues/{code}.json"), f"leagues/{code}.json")
        raw = read(f"matches/{code}.json")
        matches[code] = None if raw is None else _parse(MatchesFile, raw, f"matches/{code}.json")
    return Snapshot(index=index, leagues=leagues, matches=matches)


def _git(repo: Path, *args: str) -> bytes:
    try:
        done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", b"") or str(exc).encode()
        raise FactsError(
            f"git {args[0]} failed: {detail.decode(errors='replace').strip()}"
        ) from exc
    return done.stdout


def list_commits(repo: Path) -> list[Commit]:
    """The branch's commits, newest first."""
    out = _git(repo, "log", "--format=%H %cI").decode()
    commits = []
    for line in out.splitlines():
        sha, when = line.split(" ", 1)
        commits.append(Commit(sha=sha, when=dt.datetime.fromisoformat(when)))
    if not commits:
        raise FactsError(f"{repo} has no commits")
    return commits


def git_reader(repo: Path, sha: str) -> Reader:
    def read(path: str) -> bytes | None:
        listed = _git(repo, "ls-tree", "--name-only", sha, "--", path).decode().strip()
        return _git(repo, "show", f"{sha}:{path}") if listed == path else None

    return read


def choose_previous(commits: Sequence[Commit], now: dt.datetime) -> tuple[Commit, bool]:
    """The newest commit at least MIN_AGE before `now`, else the oldest (fallback=True).

    `commits` is newest first, as `git log` gives them."""
    if not commits:
        raise FactsError("no commits to choose from")
    cutoff = now - MIN_AGE
    for commit in commits:
        if commit.when <= cutoff:
            return commit, False
    return commits[-1], True


# --- Facts (pure) -----------------------------------------------------------------------


def _r(value: float, digits: int = 1) -> float:
    return round(value, digits)


def _change(previous: float | None, current: float, digits: int = 1) -> Change:
    if previous is None:
        return Change(previous=None, current=_r(current, digits), change=None)
    return Change(
        previous=_r(previous, digits),
        current=_r(current, digits),
        # From the rounded figures, so "50.0 to 51.4 (+1.4)" always adds up.
        change=_r(_r(current, digits) - _r(previous, digits), digits),
    )


def _key(match: MatchRecord) -> tuple[dt.date, str, str]:
    return (match.date, match.home.slug, match.away.slug)


def _run_change(team: str, before: VenueStats | None, now: VenueStats) -> RunChange | None:
    run = now.current_run
    if run is None:
        return None
    played = now.matches - (before.matches if before else 0)
    old = before.current_run if before else None
    if old is not None and old.kind == run.kind and run.length == old.length + played:
        if run.length < RUN_MIN:
            return None
        return RunChange(
            team=team,
            status="extended",
            kind=run.kind,
            length=run.length,
            previous_length=old.length,
        )
    if run.length < RUN_MIN and (old is None or old.length < RUN_MIN):
        return None
    return RunChange(
        team=team,
        status="started",
        kind=run.kind,
        length=run.length,
        ended_kind=old.kind if old else None,
        ended_length=old.length if old else None,
    )


def _droughts(team: str, before: VenueStats | None, now: VenueStats) -> list[Drought]:
    found = []
    pairs: tuple[tuple[Literal["no_score", "no_concede"], int, int], ...] = (
        ("no_score", before.no_score_streak if before else 0, now.no_score_streak),
        ("no_concede", before.no_concede_streak if before else 0, now.no_concede_streak),
    )
    for kind, previous, current in pairs:
        if current >= DROUGHT_MIN:
            found.append(
                Drought(
                    team=team,
                    kind=kind,
                    status="ongoing",
                    length=current,
                    previous_length=previous,
                )
            )
        elif previous >= DROUGHT_MIN and current < previous:
            found.append(
                Drought(
                    team=team, kind=kind, status="ended", length=current, previous_length=previous
                )
            )
    return found


def new_by_team_counts(
    old_league: LeagueFile, league: LeagueFile, matches: MatchesFile
) -> list[MatchRecord] | None:
    """The new matches, from how many more matches each team has played.

    Walks the matches newest first and takes one when both teams still have a new match
    to account for. Returns None if the counts can't all be matched up that way."""
    before = {t.team: t.all.matches for t in old_league.teams}
    owed = {t.team: t.all.matches - before.get(t.team, 0) for t in league.teams}
    if any(n < 0 for n in owed.values()):
        return None
    picked: list[MatchRecord] = []
    for match in reversed(matches.matches):
        home, away = match.home.name, match.away.name
        if owed.get(home, 0) > 0 and owed.get(away, 0) > 0:
            owed[home] -= 1
            owed[away] -= 1
            picked.append(match)
    if any(owed.values()):
        return None
    picked.reverse()
    return picked


def league_facts(
    previous: tuple[LeagueFile, MatchesFile | None] | None,
    current: tuple[LeagueFile, MatchesFile],
) -> LeagueFacts:
    """One league's changes between two snapshots of the same season.

    New results are the matches the previous snapshot didn't have. Without its matches
    file, they are found from each team's change in matches played (new_by_team_counts),
    which also catches a result football-data.co.uk added late with an earlier date."""
    league, matches = current
    old_league, old_matches = previous if previous else (None, None)
    listed: list[MatchRecord] | None
    if old_matches is not None:
        seen = {_key(m) for m in old_matches.matches}
        listed = [m for m in matches.matches if _key(m) not in seen]
    elif old_league is not None:
        listed = new_by_team_counts(old_league, league, matches)
    else:
        listed = list(matches.matches)
    previous_played = old_league.overview.matches if old_league else None
    new_count = league.overview.matches - (previous_played or 0)
    if listed is not None and len(listed) != new_count:
        listed = None  # the two ways of counting disagree: don't list a guess
    new = listed or []

    old_teams: dict[str, TeamStats] = {t.team: t for t in old_league.teams} if old_league else {}
    runs: list[RunChange] = []
    droughts: list[Drought] = []
    for team in league.teams:
        before = old_teams.get(team.team)
        played = team.all.matches - (before.all.matches if before else 0)
        if played <= 0:
            continue  # nothing new for this team
        before_all = before.all if before else None
        if (change := _run_change(team.team, before_all, team.all)) is not None:
            runs.append(change)
        droughts += _droughts(team.team, before_all, team.all)
    runs.sort(key=lambda r: (-r.length, r.team))
    droughts.sort(key=lambda d: (d.status != "ongoing", -max(d.length, d.previous_length), d.team))

    touched = {m.matchday for m in new}
    overview = league.overview
    old = old_league.overview if old_league else None
    return LeagueFacts(
        code=league.league.code.value,
        name=league.league.name,
        url=f"{SITE}#/league/{league.league.code.value}",
        results_through=overview.last_date,
        previous_results_through=old.last_date if old else None,
        matches_played=overview.matches,
        previous_matches_played=previous_played,
        new_results=new_count,
        results_listed=listed is not None,
        results=[
            Result(
                date=m.date,
                matchday=m.matchday,
                home=m.home.name,
                away=m.away.name,
                home_goals=m.home_goals,
                away_goals=m.away_goals,
                gg=m.is_gg,
            )
            for m in new
        ],
        gg_pct=_change(old.gg_pct if old else None, overview.gg_pct),
        goals_per_match=_change(old.goals_per_match if old else None, overview.goals_per_match, 2),
        over25_pct=_change(old.over25_pct if old else None, overview.over25_pct),
        runs=runs,
        droughts=droughts,
        matchdays=[
            MatchdayFacts(
                matchday=d.matchday,
                matches=d.matches,
                gg=d.gg,
                gg_pct=_r(d.gg_pct),
                teams_done=d.teams_done,
                teams=d.teams,
                complete=d.complete,
            )
            for d in league.gg_by_matchday
            if d.matchday in touched
        ],
        teams=sorted(t.team for t in league.teams),
    )


def iso_week(when: dt.datetime) -> str:
    year, week, _ = when.astimezone(dt.UTC).isocalendar()
    return f"{year}-W{week:02d}"


def _ref(commit: Commit, snapshot: Snapshot) -> SnapshotRef:
    return SnapshotRef(
        commit=commit.sha[:12],
        committed_at=commit.when,
        generated_at=snapshot.index.generated_at,
    )


def build_facts(
    current: tuple[Commit, Snapshot],
    previous: tuple[Commit, Snapshot],
    fallback: bool,
    now: dt.datetime,
) -> FactsFile:
    (cur_commit, cur), (prev_commit, prev) = current, previous
    same_season = prev.index.season == cur.index.season
    leagues = []
    for code in cur.leagues:
        before = (
            (prev.leagues[code], prev.matches[code])
            if same_season and code in prev.leagues
            else None
        )
        cur_matches = cur.matches[code]
        if cur_matches is None:
            raise FactsError(f"the latest snapshot has no matches/{code}.json")
        leagues.append(league_facts(before, (cur.leagues[code], cur_matches)))
    return FactsFile(
        week=iso_week(now),
        season=cur.index.season,
        window=Window(
            current=_ref(cur_commit, cur),
            previous=_ref(prev_commit, prev),
            fallback=fallback,
        ),
        new_results=sum(league.new_results for league in leagues),
        leagues=leagues,
    )


def render(facts: FactsFile) -> str:
    return facts.model_dump_json(indent=2) + "\n"


# --- CLI --------------------------------------------------------------------------------


def _now(text: str | None) -> dt.datetime:
    if text is None:
        return dt.datetime.now(dt.UTC)
    when = dt.datetime.fromisoformat(text)
    if when.tzinfo is None:
        raise FactsError("--now needs a timezone, such as 2026-12-15T07:43:00Z")
    return when


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--data", type=Path, required=True, help="data-branch checkout")
    parser.add_argument("--out", type=Path, required=True, help="where to write facts.json")
    parser.add_argument("--now", help="the report time, ISO 8601 with a timezone")
    parser.add_argument("--github-output", type=Path, help="append week=... to this file")
    args = parser.parse_args(argv)
    try:
        now = _now(args.now)
        commits = list_commits(args.data)
        previous, fallback = choose_previous(commits, now)
        facts = build_facts(
            (commits[0], read_snapshot(git_reader(args.data, commits[0].sha))),
            (previous, read_snapshot(git_reader(args.data, previous.sha))),
            fallback,
            now,
        )
    except FactsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(facts), encoding="utf-8")
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as out:
            out.write(f"week={facts.week}\n")
    new = facts.new_results
    note = " (fallback: no snapshot six days old yet)" if fallback else ""
    print(
        f"{facts.week}: {new} new results between {previous.sha[:12]} and "
        f"{commits[0].sha[:12]}{note} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
