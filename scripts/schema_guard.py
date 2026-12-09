"""Fail if the JSON Schemas change in a breaking way without a `schema_version` bump.

    python scripts/schema_guard.py [--base origin/main] [--schemas schemas]

Compares every `schemas/*.json` in the working tree with the same file at a git ref
(ADR-0005, amendment 1). Breaking, for a file whose `schema_version` did not go up:

- a schema file or a property removed (a rename is a removal plus an addition);
- a type changed, including a value becoming or ceasing to be nullable;
- an enum narrowed (a changed `const` counts: its old value is no longer allowed);
- a property becoming required: an optional one made required, or a new one added as
  required, since files written to the old schema would not have it.

New optional properties, new `$defs` and new schema files pass. Only the standard
library is used.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

VERSION_FIELD = "schema_version"
Schema = dict[str, object]


class GuardError(Exception):
    """The schemas could not be read or compared."""


# --- Reading schemas ----------------------------------------------------------------


def _obj(value: object) -> Schema:
    # json.loads gives str keys. Returning the same dict (not a copy) lets the comparer
    # recognise a $def it has already visited by identity.
    return cast(Schema, value) if isinstance(value, dict) else {}


def schema_version(schema: Schema) -> int | None:
    """The `const` pinned on the root `schema_version` property, if any."""
    const = _obj(_obj(schema.get("properties")).get(VERSION_FIELD)).get("const")
    return const if isinstance(const, int) and not isinstance(const, bool) else None


class _Doc:
    """One schema document, able to resolve its own `#/$defs/...` references."""

    def __init__(self, root: Schema) -> None:
        self.root = root

    def resolve(self, node: Schema) -> Schema:
        """Follow `$ref` chains to the schema they point at."""
        seen: set[str] = set()
        while isinstance(node.get("$ref"), str):
            ref = str(node["$ref"])
            if ref in seen or not ref.startswith("#/"):
                raise GuardError(f"unsupported or circular $ref {ref!r}")
            seen.add(ref)
            target: object = self.root
            for part in ref[2:].split("/"):
                target = _obj(target).get(part)
            if not isinstance(target, dict):
                raise GuardError(f"$ref {ref!r} points at nothing")
            node = _obj(target)
        return node


def _json_type(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    return "array" if isinstance(value, list) else "object"


def _branches(doc: _Doc, node: Schema) -> list[Schema]:
    """The alternatives a value may match, with refs resolved and anyOf/oneOf flattened."""
    node = doc.resolve(node)
    alternatives = node.get("anyOf", node.get("oneOf"))
    if isinstance(alternatives, list):
        return [b for alt in alternatives for b in _branches(doc, _obj(alt))]
    return [node]


def _types(node: Schema) -> set[str]:
    declared = node.get("type")
    if isinstance(declared, str):
        return {declared}
    if isinstance(declared, list):
        return {str(t) for t in declared}
    values = _allowed_values(node)
    return {_json_type(v) for v in values} if values is not None else {"any"}


def _allowed_values(node: Schema) -> list[object] | None:
    if "const" in node:
        return [node["const"]]
    enum = node.get("enum")
    return list(enum) if isinstance(enum, list) else None


# --- Comparing --------------------------------------------------------------------------


class _Comparer:
    def __init__(self, old: Schema, new: Schema) -> None:
        self.old, self.new = _Doc(old), _Doc(new)
        self.problems: list[str] = []
        self._seen: set[tuple[int, int]] = set()

    def compare(self, old: Schema, new: Schema, path: str) -> None:
        old_branches, new_branches = _branches(self.old, old), _branches(self.new, new)
        old_types = set().union(*(_types(b) for b in old_branches))
        new_types = set().union(*(_types(b) for b in new_branches))
        if old_types != new_types:
            self.problems.append(
                f"{path}: type changed from {_show(old_types)} to {_show(new_types)}"
            )
            return
        # Compare like with like: each non-null alternative against the new one of the
        # same type. Pydantic emits at most one per type (plus null for optional values).
        for old_branch in old_branches:
            kinds = _types(old_branch) - {"null"}
            match = next((b for b in new_branches if _types(b) - {"null"} == kinds), None)
            if kinds and match is not None:
                self._compare_branch(old_branch, match, path)

    def _compare_branch(self, old: Schema, new: Schema, path: str) -> None:
        # A $def reached again (shared, or recursive) was compared at its first path.
        if (id(old), id(new)) in self._seen:
            return
        self._seen.add((id(old), id(new)))
        old_values, new_values = _allowed_values(old), _allowed_values(new)
        if old_values is not None:
            if new_values is None:
                pass  # restriction lifted: every old value is still allowed
            else:
                gone = [v for v in old_values if v not in new_values]
                if gone:
                    shown = ", ".join(json.dumps(v) for v in gone)
                    self.problems.append(f"{path}: allowed values narrowed, {shown} removed")
        if "object" in _types(old):
            self._compare_object(old, new, path)
        if "array" in _types(old) and isinstance(old.get("items"), dict):
            self.compare(_obj(old.get("items")), _obj(new.get("items")), f"{path}[]")

    def _compare_object(self, old: Schema, new: Schema, path: str) -> None:
        old_props, new_props = _obj(old.get("properties")), _obj(new.get("properties"))
        old_req = {str(r) for r in _list(old.get("required"))}
        new_req = {str(r) for r in _list(new.get("required"))}
        for name, old_prop in old_props.items():
            where = f"{path}.{name}" if path else name
            if not path and name == VERSION_FIELD:
                continue  # the version itself is checked separately
            if name not in new_props:
                self.problems.append(f"{where}: property removed")
                continue
            if name in new_req and name not in old_req:
                self.problems.append(f"{where}: optional property made required")
            self.compare(_obj(old_prop), _obj(new_props[name]), where)
        for name in new_props.keys() - old_props.keys():
            if name in new_req:
                where = f"{path}.{name}" if path else name
                self.problems.append(f"{where}: new property is required")


def _list(value: object) -> list[object]:
    return list(value) if isinstance(value, list) else []


def _show(types: set[str]) -> str:
    return " | ".join(sorted(types))


def breaking_changes(old: Schema, new: Schema) -> list[str]:
    """Every breaking difference between two versions of one schema document."""
    comparer = _Comparer(old, new)
    comparer.compare(old, new, "")
    return comparer.problems


def check(old_files: dict[str, Schema], new_files: dict[str, Schema]) -> list[str]:
    """Problems across all schema files: breaking changes without a version bump."""
    problems: list[str] = []
    for name in sorted(old_files):
        old = old_files[name]
        new = new_files.get(name)
        old_version = schema_version(old)
        if new is None:
            problems.append(f"{name}: schema file removed")
            continue
        new_version = schema_version(new)
        if old_version is not None and (new_version is None or new_version < old_version):
            problems.append(f"{name}: schema_version went from {old_version} to {new_version}")
            continue
        if old_version is not None and new_version is not None and new_version > old_version:
            continue  # bumped: breaking changes are allowed
        problems += [f"{name}: {change}" for change in breaking_changes(old, new)]
    return problems


# --- I/O ---------------------------------------------------------------------------------

GitRunner = Callable[[Sequence[str]], str]


def _git(args: Sequence[str]) -> str:
    try:
        done = subprocess.run(["git", *args], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise GuardError(f"git {' '.join(args)} failed: {detail.strip()}") from exc
    return done.stdout


def _parse(text: str, where: str) -> Schema:
    try:
        data: object = json.loads(text)
    except ValueError as exc:
        raise GuardError(f"{where} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise GuardError(f"{where} is not a JSON object")
    return _obj(data)


def load_at_ref(ref: str, folder: str, git: GitRunner = _git) -> dict[str, Schema]:
    """The `*.json` files directly inside `folder` at a git ref."""
    names = git(["ls-tree", "--name-only", f"{ref}:{folder}"]).split()
    return {
        name: _parse(git(["show", f"{ref}:{folder}/{name}"]), f"{ref}:{folder}/{name}")
        for name in names
        if name.endswith(".json")
    }


def load_folder(folder: Path) -> dict[str, Schema]:
    return {p.name: _parse(p.read_text(encoding="utf-8"), str(p)) for p in folder.glob("*.json")}


def main(argv: Sequence[str] | None = None, git: GitRunner = _git) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--base", default="origin/main", help="git ref to compare against")
    parser.add_argument("--schemas", default="schemas", help="schema folder, repo-relative")
    args = parser.parse_args(argv)
    try:
        old = load_at_ref(args.base, args.schemas, git)
        new = load_folder(Path(args.schemas))
        problems = check(old, new)
    except GuardError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if not problems:
        print(f"No breaking schema changes against {args.base} ({len(new)} files).")
        return 0
    print(f"Breaking schema changes against {args.base} without a schema_version bump:")
    for problem in problems:
        print(f"  - {problem}")
    print(
        "\nBump SCHEMA_VERSION in gg_tracker_stats/export.py, run `uv run gg-tracker schemas`"
        " and update the golden files, or make the change additive (ADR-0005, amendment 1)."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
