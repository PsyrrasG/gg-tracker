"""Check that every fixture of the window that just ended has a result (ADR-0006, ADR-0015).

    python scripts/check_results_complete.py --site site-data [--fixtures FILE] [--now ISO]

Run by the build job of update-data.yml after `gg-tracker build`, before anything is
published. FILE is the `fixtures.json` currently on the data branch: the fixtures of the
window that closed just before this run (published when that window opened). Each
league fixture not marked postponed must appear in the new `site-data/matches/{code}.json`
with the same home and away team, on a date inside the window. If any is missing, the
run fails with the list and nothing is published: football-data.co.uk hasn't caught up
yet, and publishing half a round would show a misleading picture.

The check is skipped, with a notice, when there is nothing to check against:
- no FILE (no fixtures.json published yet, the first run);
- the window hasn't ended yet (a manual run mid-window);
- the window ended more than STALE_AFTER ago: fixtures publishing has stopped, which its
  own workflow reports, and results shouldn't wait on it.

Cup competitions are skipped: their teams' results live in no matches file.

Exit codes: 0 complete or skipped, 1 results missing, 2 the input can't be read.
Uses only the standard library (zoneinfo needs a time zone database: the runner's, or
the tzdata package in the uv environment).

Match data comes from football-data.co.uk; fixtures from football-data.org.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

SCHEMA_VERSION = 1
STALE_AFTER = dt.timedelta(days=8)
"""Windows last 3 or 4 days and results run twice a week, so a window that ended over
8 days ago means the fixtures pipeline hasn't published since."""
LONDON = ZoneInfo("Europe/London")
"""football-data.co.uk dates are UK dates; fixtures.json windows are London midnights."""


class InputError(Exception):
    """fixtures.json or a matches file can't be read or has the wrong shape."""


@dataclass(frozen=True)
class Fixture:
    league: str
    kickoff: dt.datetime
    home_slug: str
    home_name: str
    away_slug: str
    away_name: str

    def describe(self) -> str:
        when = self.kickoff.astimezone(dt.UTC).strftime("%a %d %b %Y %H:%M UTC")
        return (
            f"{self.league}  {when}  {self.home_name} vs {self.away_name} "
            f"({self.home_slug} v {self.away_slug})"
        )


@dataclass(frozen=True)
class Result:
    status: str  # "complete", "missing" or "skipped"
    message: str
    missing: list[Fixture] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# --- Reading -------------------------------------------------------------------------


def _object(value: object, what: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise InputError(f"{what} is not a JSON object")
    return {str(k): v for k, v in value.items()}


def _text(obj: dict[str, object], key: str, what: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value:
        raise InputError(f"{what} has no {key}")
    return value


def _instant(text: str, what: str) -> dt.datetime:
    try:
        value = dt.datetime.fromisoformat(text)
    except ValueError as exc:
        raise InputError(f"{what}: {text!r} is not an ISO 8601 date-time") from exc
    if value.tzinfo is None:
        raise InputError(f"{what}: {text!r} has no time zone")
    return value


def read_json(path: Path, what: str) -> dict[str, object]:
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read {what} at {path}: {exc}") from exc
    return _object(data, what)


@dataclass(frozen=True)
class Window:
    kind: str
    start: dt.datetime
    end: dt.datetime  # excluded

    def describe(self) -> str:
        first = self.start.astimezone(LONDON)
        last = (self.end - dt.timedelta(microseconds=1)).astimezone(LONDON)
        return f"{self.kind} {first:%a %d %b} to {last:%a %d %b %Y}"


def parse_fixtures(doc: dict[str, object]) -> tuple[Window, list[Fixture], list[str]]:
    """The window, its league fixtures still to be played, and notes on what was skipped."""
    if doc.get("schema_version") != SCHEMA_VERSION:
        raise InputError(
            f"fixtures.json has schema_version {doc.get('schema_version')!r}, "
            f"expected {SCHEMA_VERSION}"
        )
    raw_window = _object(doc.get("window"), "fixtures.json window")
    window = Window(
        kind=_text(raw_window, "kind", "fixtures.json window"),
        start=_instant(_text(raw_window, "start", "window"), "window start"),
        end=_instant(_text(raw_window, "end", "window"), "window end"),
    )
    competitions = doc.get("competitions")
    if not isinstance(competitions, list):
        raise InputError("fixtures.json has no competitions list")
    fixtures: list[Fixture] = []
    notes: list[str] = []
    for entry in competitions:
        comp = _object(entry, "a competition")
        code = _text(comp, "code", "a competition")
        listed = comp.get("fixtures")
        if not isinstance(listed, list):
            raise InputError(f"competition {code} has no fixtures list")
        if comp.get("kind") != "league":
            if listed:
                notes.append(f"{code}: a cup, {len(listed)} fixtures not checked")
            continue
        postponed = 0
        for item in listed:
            fixture = _object(item, f"a {code} fixture")
            if fixture.get("status") == "postponed":
                postponed += 1
                continue
            home = _object(fixture.get("home"), f"a {code} fixture's home team")
            away = _object(fixture.get("away"), f"a {code} fixture's away team")
            fixtures.append(
                Fixture(
                    league=code,
                    kickoff=_instant(_text(fixture, "kickoff", "a fixture"), "kickoff"),
                    home_slug=_text(home, "slug", "home team"),
                    home_name=_text(home, "name", "home team"),
                    away_slug=_text(away, "slug", "away team"),
                    away_name=_text(away, "name", "away team"),
                )
            )
        if postponed:
            notes.append(f"{code}: {postponed} postponed, not checked")
    return window, fixtures, notes


def played(site: Path, league: str) -> set[tuple[str, str, dt.date]]:
    """(home slug, away slug, date) of every match in site/matches/{league}.json."""
    doc = read_json(site / "matches" / f"{league}.json", f"matches/{league}.json")
    matches = doc.get("matches")
    if not isinstance(matches, list):
        raise InputError(f"matches/{league}.json has no matches list")
    found: set[tuple[str, str, dt.date]] = set()
    for item in matches:
        match = _object(item, f"a {league} match")
        home = _object(match.get("home"), "home team")
        away = _object(match.get("away"), "away team")
        try:
            day = dt.date.fromisoformat(_text(match, "date", f"a {league} match"))
        except ValueError as exc:
            raise InputError(f"a {league} match has a bad date") from exc
        found.add((_text(home, "slug", "home"), _text(away, "slug", "away"), day))
    return found


# --- The check -------------------------------------------------------------------------


def check(previous: dict[str, object] | None, site: Path, now: dt.datetime) -> Result:
    if previous is None:
        return Result(
            "skipped", "No fixtures.json on the data branch yet (first run); nothing to check."
        )
    window, fixtures, notes = parse_fixtures(previous)
    if now < window.end:
        return Result(
            "skipped",
            f"The published window ({window.describe()}) hasn't ended yet; nothing to check.",
        )
    if now - window.end > STALE_AFTER:
        return Result(
            "skipped",
            f"The published fixtures are for {window.describe()}, which ended more than "
            f"{STALE_AFTER.days} days ago: fixtures publishing seems to have stopped "
            "(see update-fixtures.yml). Not checking.",
        )
    first_day = window.start.astimezone(LONDON).date()
    last_day = (window.end - dt.timedelta(microseconds=1)).astimezone(LONDON).date()
    cache: dict[str, set[tuple[str, str, dt.date]]] = {}
    missing: list[Fixture] = []
    for fixture in fixtures:
        if fixture.league not in cache:
            cache[fixture.league] = played(site, fixture.league)
        if not any(
            home == fixture.home_slug and away == fixture.away_slug and first_day <= day <= last_day
            for home, away, day in cache[fixture.league]
        ):
            missing.append(fixture)
    have = len(fixtures) - len(missing)
    if missing:
        return Result(
            "missing",
            f"{len(missing)} of {len(fixtures)} fixtures in {window.describe()} have no "
            "result in the fetched CSVs yet. Nothing was published.",
            missing=missing,
            notes=notes,
        )
    return Result(
        "complete",
        f"{have} of {len(fixtures)} fixtures in {window.describe()} have results.",
        notes=notes,
    )


# --- CLI ---------------------------------------------------------------------------------


def _summary(result: Result) -> str:
    lines = ["### Results completeness", "", result.message]
    if result.missing:
        lines += ["", "Missing:", ""] + [f"- `{f.describe()}`" for f in result.missing]
        lines += [
            "",
            "Rerun update-data.yml once football-data.co.uk has these results. If a match "
            "won't be played this window (postponed or abandoned after the fixtures were "
            "published), run it by hand with `skip_completeness`.",
        ]
    lines += [f"- {note}" for note in result.notes]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--site", type=Path, required=True, help="the new build (site-data)")
    parser.add_argument("--fixtures", type=Path, help="fixtures.json from the data branch")
    parser.add_argument("--now", help="ISO 8601 time with a zone (default: the clock)")
    args = parser.parse_args(argv)
    try:
        now = _instant(args.now, "--now") if args.now else dt.datetime.now(dt.UTC)
        previous = (
            read_json(args.fixtures, "fixtures.json")
            if args.fixtures is not None and args.fixtures.is_file()
            else None
        )
        result = check(previous, args.site, now)
    except InputError as exc:
        print(f"::error title=Completeness check failed::{exc}", file=sys.stderr)
        return 2

    if result.status == "missing":
        print(
            f"::error title={len(result.missing)} results missing::{result.message}",
            file=sys.stderr,
        )
        for fixture in result.missing:
            print(f"  missing: {fixture.describe()}", file=sys.stderr)
    else:
        print(f"::notice title=Results completeness::{result.message}")
    for note in result.notes:
        print(f"  note: {note}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(_summary(result))
    return 1 if result.status == "missing" else 0


if __name__ == "__main__":
    sys.exit(main())
