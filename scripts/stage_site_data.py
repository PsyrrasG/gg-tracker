"""Copy the `data` branch's JSON into the built site, or fail clearly (ADR-0006).

    python scripts/stage_site_data.py DATA_CHECKOUT SITE_DIST [--schemas schemas]
        [--github-output]

Run by the `build` job of pages.yml after `pnpm build`. It copies `index.json` and
the league and matches files it lists into `SITE_DIST/data/`, where the site reads them
(`/gg-tracker/data/`), plus `findings.json` and `fixtures.json` when the branch has
them. Nothing else from the branch is copied: no README, no `.git`.

It refuses to stage data the site can't read: a missing checkout or `index.json`, a
`schema_version` other than the one in `schemas/index.schema.json` (for example right
after a bump, before update-data.yml has republished), or a listed league file that is
missing or has an unsafe path. A `findings.json` with a different `schema_version` is
refused too, and so is a `fixtures.json` whose `schema_version` differs from
`schemas/fixtures.schema.json`. Either one absent (before its first publish) is only
noted: its page then says it isn't published yet.

Only the standard library is used (it runs on the runner's system Python).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

INDEX = "index.json"
FINDINGS = "findings.json"
FIXTURES = "fixtures.json"
INDEX_SCHEMA = "index.schema.json"
FIXTURES_SCHEMA = "fixtures.schema.json"
DATA_FOLDER = "data"


class StageError(Exception):
    """The data can't be staged; the message says why and what to do."""


@dataclass(frozen=True)
class Staged:
    season: str
    generated_at: str
    schema_version: int
    files: list[str]
    findings: bool = False
    fixtures: bool = False


def _read_json(path: Path, what: str) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise StageError(f"{what} not found at {path}") from exc
    except (OSError, ValueError) as exc:
        raise StageError(f"{what} at {path} can't be read as JSON: {exc}") from exc


def expected_version(schemas: Path, name: str = INDEX_SCHEMA) -> int:
    """The `schema_version` const pinned by a schema (default schemas/index.schema.json)."""
    schema = _read_json(schemas / name, name)
    props = schema.get("properties") if isinstance(schema, dict) else None
    field = props.get("schema_version") if isinstance(props, dict) else None
    const = field.get("const") if isinstance(field, dict) else None
    if not isinstance(const, int) or isinstance(const, bool):
        raise StageError(f"{schemas / name} has no integer schema_version const")
    return const


def _safe_relative(name: object) -> str:
    """A league file path from index.json, if it stays inside the data folder."""
    if not isinstance(name, str) or not name or "\\" in name:
        raise StageError(f"index.json lists an invalid file path: {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or path.suffix != ".json":
        raise StageError(f"index.json lists an unsafe file path: {name!r}")
    return path.as_posix()


def stage(checkout: Path, dist: Path, schemas: Path) -> Staged:
    """Check the data checkout and copy its files into `dist/data/`."""
    if not checkout.is_dir():
        raise StageError(
            f"no data branch checkout at {checkout}. "
            "Has update-data.yml published the data branch yet?"
        )
    if not dist.is_dir():
        raise StageError(f"no built site at {dist}. Run `pnpm build` first.")
    index = _read_json(checkout / INDEX, "data branch index.json")
    if not isinstance(index, dict):
        raise StageError("data branch index.json is not a JSON object")

    want = expected_version(schemas)
    have = index.get("schema_version")
    if have != want:
        raise StageError(
            f"data branch has schema_version {have!r} but this site expects {want}. "
            "Run update-data.yml to republish the data with the current schema."
        )

    leagues = index.get("leagues")
    if not isinstance(leagues, list) or not leagues:
        raise StageError("data branch index.json lists no leagues")
    files = [
        _safe_relative(entry.get("file") if isinstance(entry, dict) else None) for entry in leagues
    ]
    # matches/{code}.json is optional in the index (older data has none).
    files += [
        _safe_relative(entry["matches_file"])
        for entry in leagues
        if isinstance(entry, dict) and entry.get("matches_file") is not None
    ]
    missing = [f for f in files if not (checkout / f).is_file()]
    if missing:
        raise StageError(f"data branch is missing files listed in index.json: {missing}")

    has_findings = (checkout / FINDINGS).is_file()
    if has_findings:
        findings = _read_json(checkout / FINDINGS, "data branch findings.json")
        version = findings.get("schema_version") if isinstance(findings, dict) else None
        if version != want:
            raise StageError(
                f"data branch findings.json has schema_version {version!r} but this site "
                f"expects {want}. Run update-data.yml to republish the data."
            )
        files.append(FINDINGS)

    has_fixtures = (checkout / FIXTURES).is_file()
    if has_fixtures:
        fixtures = _read_json(checkout / FIXTURES, "data branch fixtures.json")
        version = fixtures.get("schema_version") if isinstance(fixtures, dict) else None
        want_fixtures = expected_version(schemas, FIXTURES_SCHEMA)
        if version != want_fixtures:
            raise StageError(
                f"data branch fixtures.json has schema_version {version!r} but this site "
                f"expects {want_fixtures}. Run update-fixtures.yml to republish it."
            )
        files.append(FIXTURES)

    target = dist / DATA_FOLDER
    if target.exists():
        shutil.rmtree(target)
    for rel in [INDEX, *files]:
        (target / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(checkout / rel, target / rel)
    return Staged(
        season=str(index.get("season")),
        generated_at=str(index.get("generated_at")),
        schema_version=want,
        files=[INDEX, *files],
        findings=has_findings,
        fixtures=has_fixtures,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("checkout", type=Path, help="checkout of the data branch")
    parser.add_argument("dist", type=Path, help="the built site (apps/web/dist)")
    parser.add_argument("--schemas", type=Path, default=Path("schemas"))
    parser.add_argument(
        "--github-output",
        action="store_true",
        help="also write schema_version=N to $GITHUB_OUTPUT",
    )
    args = parser.parse_args(argv)
    try:
        staged = stage(args.checkout, args.dist, args.schemas)
    except StageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(
        f"Staged {len(staged.files)} files into {args.dist / DATA_FOLDER}: season "
        f"{staged.season}, generated {staged.generated_at}, "
        f"schema_version {staged.schema_version}"
    )
    for name in staged.files:
        print(f"  {name}")
    if not staged.findings:
        print(f"Note: no {FINDINGS} on the data branch yet; the findings page will say so.")
    if not staged.fixtures:
        print(f"Note: no {FIXTURES} on the data branch yet; the fixtures page will say so.")
    output = os.environ.get("GITHUB_OUTPUT")
    if args.github_output and output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"schema_version={staged.schema_version}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
