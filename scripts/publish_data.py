"""Check the built site JSON and copy it onto a checkout of the `data` branch (ADR-0006).

    python scripts/publish_data.py validate SITE_DIR [--schemas schemas]
    python scripts/publish_data.py sync SITE_DIR DATA_DIR --readme FILE --message-file FILE
    python scripts/publish_data.py validate-fixtures SITE_DIR [--schemas schemas]
    python scripts/publish_data.py sync-fixtures SITE_DIR DATA_DIR --readme FILE \
        --message-file FILE

`validate` and `validate-fixtures` check files against `schemas/` (they need
`jsonschema`, a dev dependency, so run them with `uv run`). The two `sync` commands use
only the standard library and run on the runner's system Python (3.12 or newer) in the
job that holds the write token. They copy files only when the data really changed: a
rebuild that changes nothing but `generated_at` leaves the data branch alone, so every
commit there is a real update.

The data branch has two writers (ADR-0006 amendment 2): update-data.yml publishes the
results files with `sync`, update-fixtures.yml publishes `fixtures.json` with
`sync-fixtures`. Each touches only its own files (and the shared README), so neither
drops the other's.

Match data comes from football-data.co.uk (https://www.football-data.co.uk/); fixtures
from football-data.org (https://www.football-data.org/).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

INDEX = "index.json"
FINDINGS = "findings.json"
FIXTURES = "fixtures.json"
LEAGUES = "leagues"
MATCHES = "matches"
README = "README.md"
INDEX_SCHEMA = "index.schema.json"
LEAGUE_SCHEMA = "league.schema.json"
FINDINGS_SCHEMA = "findings.schema.json"
MATCHES_SCHEMA = "matches.schema.json"
FIXTURES_SCHEMA = "fixtures.schema.json"
VOLATILE_KEYS = ("generated_at",)
HALF_DAY = dt.timedelta(hours=12)
"""Keys ignored when deciding whether index.json or findings.json really changed."""

# A JSON object as json.loads returns it. Values stay `object` so callers must check.
JsonObject = dict[str, object]


class DataError(Exception):
    """The site JSON is missing, malformed or does not match its schema."""


# --- Reading -----------------------------------------------------------------------


def data_files(root: Path) -> list[str]:
    """Paths of the results JSON files under root, relative and sorted. Ignores the rest.

    `fixtures.json` is deliberately not one of them: `sync` deletes and replaces exactly
    these files, and the results build has no fixtures.json, so listing it here would
    unpublish the fixtures on every results run. `sync-fixtures` handles it instead."""
    found = [name for name in (INDEX, FINDINGS) if (root / name).is_file()]
    for folder in (LEAGUES, MATCHES):
        if (root / folder).is_dir():
            found += sorted(f"{folder}/{p.name}" for p in (root / folder).iterdir() if p.is_file())
    return found


def _schema_for(rel: str) -> str:
    """The schema a data file is validated against."""
    if rel == INDEX:
        return INDEX_SCHEMA
    if rel == FINDINGS:
        return FINDINGS_SCHEMA
    return MATCHES_SCHEMA if rel.startswith(f"{MATCHES}/") else LEAGUE_SCHEMA


def load_object(path: Path) -> JsonObject:
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DataError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise DataError(f"{path} is not a JSON object")
    return {str(k): v for k, v in data.items()}


# --- validate ------------------------------------------------------------------------


def validate(site: Path, schemas: Path) -> list[str]:
    """Every problem with the site JSON in `site`, or an empty list if it is all valid."""
    from jsonschema import Draft202012Validator  # dev dependency; only `validate` needs it

    if not (site / INDEX).is_file():
        return [f"{site / INDEX} is missing"]
    validators = {
        name: Draft202012Validator(load_object(schemas / name))
        for name in (INDEX_SCHEMA, LEAGUE_SCHEMA, FINDINGS_SCHEMA, MATCHES_SCHEMA)
    }
    problems: list[str] = []
    for rel in data_files(site):
        if not rel.endswith(".json"):
            problems.append(f"{rel}: unexpected file")
            continue
        try:
            data = load_object(site / rel)
        except DataError as exc:
            problems.append(str(exc))
            continue
        validator = validators[_schema_for(rel)]
        for error in sorted(validator.iter_errors(data), key=lambda e: list(e.path)):
            where = "/".join(str(p) for p in error.path) or "(root)"
            problems.append(f"{rel}: {where}: {error.message}")
    if problems:
        return problems
    listed = {
        str(entry[key])
        for entry in _leagues(load_object(site / INDEX))
        for key in ("file", "matches_file")
        if entry.get(key) is not None
    }
    present = set(data_files(site)) - {INDEX, FINDINGS}
    problems += [f"index.json lists {f}, which is missing" for f in sorted(listed - present)]
    problems += [f"{f} is not listed in index.json" for f in sorted(present - listed)]
    return problems


# --- sync ------------------------------------------------------------------------------


def _comparable(root: Path, rel: str) -> object:
    """A file's content for change detection: index.json and findings.json without
    their timestamps, every other file byte for byte."""
    if rel not in (INDEX, FINDINGS):
        return (root / rel).read_bytes()
    data = load_object(root / rel)
    return {k: v for k, v in data.items() if k not in VOLATILE_KEYS}


def findings_change(new: Path, old: Path) -> str | None:
    """ "added" or "updated" when findings.json would change on the data branch, else None.

    Refuses to remove it: a build that lost its historical CSVs should fail (build with
    --require-findings), not quietly unpublish the findings page.
    """
    in_new, in_old = (new / FINDINGS).is_file(), (old / FINDINGS).is_file()
    if in_old and not in_new:
        raise DataError(
            f"{FINDINGS} is on the data branch but missing from the new build; refusing to "
            "remove it (build with --require-findings)"
        )
    if not in_new:
        return None
    if not in_old:
        return "added"
    return "updated" if _comparable(new, FINDINGS) != _comparable(old, FINDINGS) else None


def has_real_changes(new: Path, old: Path, readme: Path) -> bool:
    """True if the published data or README would change beyond `generated_at`."""
    old_readme = old / README
    if not old_readme.is_file() or old_readme.read_bytes() != readme.read_bytes():
        return True
    files = data_files(new)
    if files != data_files(old):
        return True
    return any(_comparable(new, rel) != _comparable(old, rel) for rel in files)


def _leagues(index: Mapping[str, object]) -> list[Mapping[str, object]]:
    entries = index.get("leagues")
    if not isinstance(entries, list):
        raise DataError("index.json has no leagues list")
    return [e for e in entries if isinstance(e, dict)]


def commit_message(
    new_index: JsonObject,
    old_index: JsonObject | None,
    run_url: str = "",
    findings: str | None = None,
) -> str:
    """A commit message naming the season and the dates the update covers, and whether
    findings.json was added or updated."""
    season = str(new_index.get("season"))
    new = {str(e["code"]): e for e in _leagues(new_index)}
    latest = max(str(e["last_date"]) for e in new.values())
    same_season = old_index is not None and old_index.get("season") == season
    old = {str(e["code"]): e for e in _leagues(old_index)} if same_season and old_index else {}
    previous = max((str(e["last_date"]) for e in old.values()), default=None)

    if old_index is None:
        subject = f"chore(data): {season} first publish, results through {latest}"
    elif not same_season:
        subject = f"chore(data): {season} new season, results through {latest}"
    elif previous == latest:
        subject = f"chore(data): {season} refresh, results still through {latest}"
    else:
        subject = f"chore(data): {season} results {previous} to {latest}"

    lines = [subject, ""]
    for code, entry in new.items():
        was = old.get(code)
        matches, last = entry["matches"], entry["last_date"]
        if was is None:
            lines.append(f"{code} {entry['name']}: {matches} matches, last {last}")
        else:
            lines.append(
                f"{code} {entry['name']}: {was['matches']} -> {matches} matches, "
                f"last {was['last_date']} -> {last}"
            )
    if findings is not None:
        lines.append(f"{FINDINGS}: {findings} (completed seasons)")
    lines += ["", f"Generated at {new_index.get('generated_at')}."]
    if run_url:
        lines.append(f"Workflow run: {run_url}")
    lines.append("Match data from football-data.co.uk (https://www.football-data.co.uk/).")
    return "\n".join(lines) + "\n"


def sync(new: Path, old: Path, readme: Path, run_url: str = "") -> str | None:
    """Replace the data in `old` with `new` if it really changed. Returns the commit
    message, or None when there is nothing to publish (and `old` is left untouched)."""
    findings = findings_change(new, old)
    if not has_real_changes(new, old, readme):
        return None
    old_index = load_object(old / INDEX) if (old / INDEX).is_file() else None
    message = commit_message(load_object(new / INDEX), old_index, run_url, findings)
    for rel in data_files(old):
        (old / rel).unlink()
    for rel in data_files(new):
        target = old / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(new / rel, target)
    shutil.copyfile(readme, old / README)
    return message


# --- fixtures.json ---------------------------------------------------------------------


def validate_fixtures(site: Path, schemas: Path) -> list[str]:
    """Every problem with `site/fixtures.json`, or an empty list if it is valid."""
    from jsonschema import Draft202012Validator  # dev dependency; only validation needs it

    if not (site / FIXTURES).is_file():
        return [f"{site / FIXTURES} is missing"]
    try:
        data = load_object(site / FIXTURES)
    except DataError as exc:
        return [str(exc)]
    validator = Draft202012Validator(load_object(schemas / FIXTURES_SCHEMA))
    return [
        f"{FIXTURES}: {'/'.join(str(p) for p in error.path) or '(root)'}: {error.message}"
        for error in sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    ]


def _fixtures_comparable(root: Path) -> object:
    data = load_object(root / FIXTURES)
    return {k: v for k, v in data.items() if k not in VOLATILE_KEYS}


def fixtures_message(fixtures: JsonObject, run_url: str = "") -> str:
    """A commit message naming the window and the fixture count per competition."""
    window = fixtures.get("window")
    if not isinstance(window, dict):
        raise DataError("fixtures.json has no window")
    competitions = fixtures.get("competitions")
    if not isinstance(competitions, list):
        raise DataError("fixtures.json has no competitions list")
    counts = [
        (str(c.get("code")), str(c.get("name")), len(c.get("fixtures") or []))
        for c in competitions
        if isinstance(c, dict)
    ]
    total = sum(n for _, _, n in counts)
    # Window bounds are London midnights stored in UTC (23:00Z the day before in summer).
    # London is at most an hour off UTC, so 12 h inside each bound is on the right date.
    try:
        start = dt.datetime.fromisoformat(str(window.get("start"))) + HALF_DAY
        last = dt.datetime.fromisoformat(str(window.get("end"))) - HALF_DAY
    except ValueError as exc:
        raise DataError(f"fixtures.json window has a bad date: {exc}") from exc
    subject = (
        f"chore(data): fixtures, {window.get('kind')} {start:%Y-%m-%d} to {last:%Y-%m-%d}, "
        f"{total} fixtures"
    )
    lines = [subject, ""]
    lines += [f"{code} {name}: {n} fixtures" for code, name, n in counts]
    lines += ["", f"Generated at {fixtures.get('generated_at')}."]
    if run_url:
        lines.append(f"Workflow run: {run_url}")
    lines.append("Upcoming fixtures from football-data.org (https://www.football-data.org/).")
    return "\n".join(lines) + "\n"


def sync_fixtures(new: Path, old: Path, readme: Path, run_url: str = "") -> str | None:
    """Copy `new/fixtures.json` (and the README) onto the data checkout `old` if it really
    changed. Touches no other file. Returns the commit message, or None when there is
    nothing to publish (and `old` is left untouched).

    Refuses a checkout without index.json: fixtures are published next to the results,
    never onto an empty branch."""
    if not (old / INDEX).is_file():
        raise DataError(
            f"{old / INDEX} is missing: the data branch has no results yet. "
            "Run update-data.yml first; fixtures are never published on their own."
        )
    if not (new / FIXTURES).is_file():
        raise DataError(f"{new / FIXTURES} is missing")
    new_fixtures = load_object(new / FIXTURES)
    message = fixtures_message(new_fixtures, run_url)
    old_readme = old / README
    same_readme = old_readme.is_file() and old_readme.read_bytes() == readme.read_bytes()
    same_fixtures = (old / FIXTURES).is_file() and _fixtures_comparable(
        new
    ) == _fixtures_comparable(old)
    if same_readme and same_fixtures:
        return None
    shutil.copyfile(new / FIXTURES, old / FIXTURES)
    shutil.copyfile(readme, old / README)
    return message


# --- CLI ---------------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate", help="Validate site JSON against the schemas.")
    check.add_argument("site", type=Path)
    check.add_argument("--schemas", type=Path, default=Path("schemas"))
    copy = commands.add_parser("sync", help="Copy site JSON onto a data-branch checkout.")
    copy.add_argument("site", type=Path)
    copy.add_argument("data", type=Path)
    copy.add_argument("--readme", type=Path, required=True)
    copy.add_argument("--message-file", type=Path, required=True)
    copy.add_argument("--run-url", default="")
    check_fx = commands.add_parser(
        "validate-fixtures", help="Validate fixtures.json against its schema."
    )
    check_fx.add_argument("site", type=Path)
    check_fx.add_argument("--schemas", type=Path, default=Path("schemas"))
    copy_fx = commands.add_parser(
        "sync-fixtures", help="Copy fixtures.json onto a data-branch checkout."
    )
    copy_fx.add_argument("site", type=Path)
    copy_fx.add_argument("data", type=Path)
    copy_fx.add_argument("--readme", type=Path, required=True)
    copy_fx.add_argument("--message-file", type=Path, required=True)
    copy_fx.add_argument("--run-url", default="")
    args = parser.parse_args(argv)

    try:
        if args.command == "validate":
            problems = validate(args.site, args.schemas)
            for problem in problems:
                print(f"invalid: {problem}", file=sys.stderr)
            if problems:
                return 1
            print(f"{len(data_files(args.site))} files in {args.site} match {args.schemas}")
            return 0
        if args.command == "validate-fixtures":
            problems = validate_fixtures(args.site, args.schemas)
            for problem in problems:
                print(f"invalid: {problem}", file=sys.stderr)
            if problems:
                return 1
            print(f"{args.site / FIXTURES} matches {args.schemas / FIXTURES_SCHEMA}")
            return 0
        if args.command == "sync-fixtures":
            message = sync_fixtures(args.site, args.data, args.readme, args.run_url)
        else:
            message = sync(args.site, args.data, args.readme, args.run_url)
    except DataError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if message is None:
        print("No real changes (at most generated_at differs); nothing to publish.")
        return 0
    args.message_file.write_text(message, encoding="utf-8")
    print(message, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
