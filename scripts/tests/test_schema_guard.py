"""Tests for scripts/schema_guard.py: breaking schema changes need a schema_version bump."""

from __future__ import annotations

import copy
import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from schema_guard import GuardError, breaking_changes, check, load_at_ref, main, schema_version

REPO = Path(__file__).resolve().parents[2]
Schema = dict[str, object]


def real(name: str) -> Schema:
    data = json.loads((REPO / "schemas" / name).read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def schema(version: int = 1) -> Schema:
    """A small schema shaped like Pydantic's output: refs, nullable, enum, const, arrays."""
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "schema_version": {"const": version, "default": version, "type": "integer"},
            "season": {"type": "string"},
            "note": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None},
            "source": {"$ref": "#/$defs/Source"},
            "teams": {"type": "array", "items": {"$ref": "#/$defs/Team"}},
        },
        "required": ["season", "source", "teams"],
        "$defs": {
            "Source": {
                "type": "object",
                "properties": {"name": {"const": "football-data.co.uk", "type": "string"}},
                "required": ["name"],
            },
            "Venue": {"enum": ["home", "away"], "type": "string"},
            "Team": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "venue": {"$ref": "#/$defs/Venue"},
                    "rate": {"anyOf": [{"type": "number"}, {"type": "null"}]},
                    "next": {"anyOf": [{"$ref": "#/$defs/Team"}, {"type": "null"}]},
                },
                "required": ["name", "venue", "rate"],
            },
        },
    }


def at(doc: Schema, *path: str) -> Schema:
    node: object = doc
    for part in path:
        assert isinstance(node, dict)
        node = node[part]
    assert isinstance(node, dict)
    return node


def changed(edit: str) -> Schema:
    """A copy of schema() with one edit applied (edits are named in the tests)."""
    new = copy.deepcopy(schema())
    team = at(new, "$defs", "Team")
    match edit:
        case "remove":
            del at(team, "properties")["rate"]
            team["required"] = ["name", "venue"]
        case "rename":
            props = at(team, "properties")
            props["goal_rate"] = props.pop("rate")
            team["required"] = ["name", "venue", "goal_rate"]
        case "type":
            at(new, "properties")["season"] = {"type": "integer"}
        case "nullable":
            at(team, "properties")["name"] = {"anyOf": [{"type": "string"}, {"type": "null"}]}
        case "not-nullable":
            at(team, "properties")["rate"] = {"type": "number"}
        case "enum-narrowed":
            at(new, "$defs", "Venue")["enum"] = ["home"]
        case "enum-widened":
            at(new, "$defs", "Venue")["enum"] = ["home", "away", "neutral"]
        case "const-changed":
            at(new, "$defs", "Source", "properties", "name")["const"] = "someone-else"
        case "made-required":
            new["required"] = ["season", "source", "teams", "note"]
        case "made-optional":
            new["required"] = ["season", "source"]
        case "new-optional":
            at(team, "properties")["form"] = {"type": "string", "default": ""}
            at(new, "properties")["extra"] = {"$ref": "#/$defs/Extra"}
            at(new, "$defs")["Extra"] = {"type": "object", "properties": {}}
        case "new-required":
            at(team, "properties")["form"] = {"type": "string"}
            team["required"] = ["name", "venue", "rate", "form"]
        case "descriptions":
            at(team, "properties", "name")["description"] = "The club's name."
            at(team, "properties", "name")["title"] = "Team name"
        case _:
            raise AssertionError(edit)
    return new


# --- What counts as breaking ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        ("remove", "teams[].rate: property removed"),
        ("type", "season: type changed from string to integer"),
        ("nullable", "teams[].name: type changed from string to null | string"),
        ("not-nullable", "teams[].rate: type changed from null | number to number"),
        ("enum-narrowed", 'teams[].venue: allowed values narrowed, "away" removed'),
        ("const-changed", 'source.name: allowed values narrowed, "football-data.co.uk" removed'),
        ("made-required", "note: optional property made required"),
        ("new-required", "teams[].form: new property is required"),
    ],
)
def test_breaking_changes_are_reported(edit: str, expected: str) -> None:
    assert breaking_changes(schema(), changed(edit)) == [expected]


def test_a_rename_is_a_removal_plus_a_new_property() -> None:
    assert breaking_changes(schema(), changed("rename")) == [
        "teams[].rate: property removed",
        "teams[].goal_rate: new property is required",
    ]


@pytest.mark.parametrize(
    "edit",
    # enum-widened and made-optional pass by design: files written to the old schema
    # still validate. ADR-0005 amendment 1 lists them as known gaps for readers.
    ["new-optional", "descriptions", "enum-widened", "made-optional"],
)
def test_additive_changes_pass(edit: str) -> None:
    assert breaking_changes(schema(), changed(edit)) == []


def test_unchanged_schemas_pass() -> None:
    assert breaking_changes(schema(), schema()) == []
    for name in ("index.schema.json", "league.schema.json"):
        assert breaking_changes(real(name), real(name)) == []


def test_a_recursive_def_is_compared_once_and_terminates() -> None:
    new = changed("type")
    at(new, "$defs", "Team", "properties")["name"] = {"type": "integer"}
    assert breaking_changes(schema(), new) == [
        "season: type changed from string to integer",
        "teams[].name: type changed from string to integer",
    ]


def test_a_real_schema_with_a_removed_nested_field_is_caught() -> None:
    new = real("league.schema.json")
    del at(new, "$defs", "LastMatch", "properties")["opponent"]
    assert breaking_changes(real("league.schema.json"), new) == [
        "teams[].last_match.opponent: property removed"
    ]


def test_a_bad_ref_is_an_error() -> None:
    new = schema()
    at(new, "properties")["source"] = {"$ref": "#/$defs/Missing"}
    with pytest.raises(GuardError, match="points at nothing"):
        breaking_changes(schema(), new)


# --- The version rule -------------------------------------------------------------------------


def test_schema_version_is_read_from_the_root_const() -> None:
    assert schema_version(schema(3)) == 3
    assert schema_version({"properties": {}}) is None
    assert schema_version(real("index.schema.json")) == 1


def test_breaking_changes_pass_with_a_version_bump() -> None:
    bumped = changed("remove")
    at(bumped, "properties", "schema_version")["const"] = 2
    assert check({"a.json": schema()}, {"a.json": bumped}) == []


def test_breaking_changes_fail_without_a_bump() -> None:
    assert check({"a.json": schema()}, {"a.json": changed("remove")}) == [
        "a.json: teams[].rate: property removed"
    ]


def test_the_version_may_not_go_down_or_disappear() -> None:
    gone = schema()
    del at(gone, "properties")["schema_version"]
    assert check({"a.json": schema(2)}, {"a.json": schema(1), "b.json": gone}) == [
        "a.json: schema_version went from 2 to 1"
    ]
    assert check({"b.json": schema()}, {"b.json": gone}) == [
        "b.json: schema_version went from 1 to None"
    ]


def test_removing_a_schema_file_is_breaking_and_adding_one_is_not() -> None:
    assert check({"a.json": schema()}, {"b.json": schema()}) == ["a.json: schema file removed"]
    assert check({}, {"b.json": schema()}) == []


# --- Git and the CLI ---------------------------------------------------------------------------


class FakeGit:
    def __init__(self, files: dict[str, str]) -> None:
        self.files = files
        self.calls: list[list[str]] = []

    def __call__(self, args: Sequence[str]) -> str:
        self.calls.append(list(args))
        if args[0] == "ls-tree":
            return "\n".join([*self.files, "README.md"]) + "\n"
        name = args[1].rsplit("/", 1)[1]
        return self.files[name]


def test_load_at_ref_reads_only_json_files() -> None:
    git = FakeGit({"a.json": json.dumps(schema())})
    assert load_at_ref("origin/main", "schemas", git) == {"a.json": schema()}
    assert git.calls[0] == ["ls-tree", "--name-only", "origin/main:schemas"]
    assert git.calls[1] == ["show", "origin/main:schemas/a.json"]


def test_load_at_ref_rejects_bad_json() -> None:
    with pytest.raises(GuardError, match="not valid JSON"):
        load_at_ref("origin/main", "schemas", FakeGit({"a.json": "{oops"}))


def write_schemas(folder: Path, files: dict[str, Schema]) -> None:
    folder.mkdir()
    for name, doc in files.items():
        (folder / name).write_text(json.dumps(doc), encoding="utf-8")


def test_cli_passes_and_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    write_schemas(tmp_path / "schemas", {"a.json": changed("new-optional")})
    git = FakeGit({"a.json": json.dumps(schema())})
    assert main([], git) == 0
    assert "No breaking schema changes against origin/main" in capsys.readouterr().out

    (tmp_path / "schemas" / "a.json").write_text(json.dumps(changed("remove")), encoding="utf-8")
    assert main(["--base", "origin/feature"], git) == 1
    out = capsys.readouterr().out
    assert "a.json: teams[].rate: property removed" in out
    assert "Bump SCHEMA_VERSION" in out


def test_cli_reports_git_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(args: Sequence[str]) -> str:
        raise GuardError("git ls-tree failed: unknown revision")

    monkeypatch.chdir(tmp_path)
    assert main([], broken) == 2
    assert "unknown revision" in capsys.readouterr().err


def test_cli_against_the_real_repo() -> None:
    """End to end with real git: HEAD's schemas against the working tree's."""
    assert main(["--base", "HEAD", "--schemas", str(Path("schemas"))]) == 0
