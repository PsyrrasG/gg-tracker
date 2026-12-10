# ADR-0005: The JSON data contract

- **Status:** Accepted
- **Date:** 2026-12-08

> Related: [ADR-0001](0001-static-site-build-time-computation.md) (static site,
> build-time computation), [ADR-0003](0003-matchday-derivation.md) (derived matchdays).

## Context

gg-tracker has no backend. All stats are computed at build time by `gg-tracker-stats`
and published as files: the React site on GitHub Pages reads them, and the MCP server
fetches the same files over HTTPS. Three programs in two languages depend on the shape
of this data, and a scheduled job will rebuild it every matchday. We need a contract
that is explicit, checked and versioned, and output whose diffs show only real changes.

## Decision

### Static JSON, one index plus one file per league

`gg_tracker_stats.export.export_site` writes:

- `index.json`: `schema_version`, `season`, `generated_at`, `source` (the
  football-data.co.uk name, URL, a credit line and the responsible-gambling note) and,
  per league, its code, name, match count, last match date and file path.
- `leagues/{code}.json`: `schema_version`, `league`, `season`, `overview`,
  `gg_by_matchday`, and `teams` (all, home and away views, runs, last 5, streaks and
  last match).

A page loads the small index, then only the league it shows. Static files need no
server, cost nothing on GitHub Pages and are cached by any CDN. The credit and the
note travel with the data, so any consumer can show them.

### Dedicated export models

The files are built from Pydantic models in `export.py`, not by dumping the internal
stats models. Their names (`IndexFile`, `LeagueIndexEntry`, `LeagueFile`,
`LeagueOverview`, `MatchdayStats`, `TeamStats`, `VenueStats`, `Run`, `RunRecord`,
`LastMatch`, `LeagueRef`, `Source`) become the schema's type names and so the
TypeScript type names. A test pins them, and renaming one is a contract change. The export models copy
from the internal ones by field name. If an internal field is renamed or removed,
the export fails loudly rather than quietly changing the files. New internal fields
reach the files only when someone adds them to an export model.

### `schema_version`: an integer, bumped on breaking changes

Every file carries `"schema_version": 1`. The version goes up when a change could break
an existing reader:

- removing or renaming a field, or changing its type or nullability;
- changing a unit or meaning (percentages are 0 to 100; matchdays follow ADR-0003);
- moving or renaming files.

Adding a new field is not breaking: readers ignore fields they don't know, and the
schema is regenerated. The schemas pin the version with `const`, so a reader built
against version 1 rejects version 2 instead of misreading it.

### Deterministic output

The same input always gives the same bytes:

- keys in model field order, and teams sorted by name;
- floats at full precision, using the shortest text that reads back as the same value.
  Rounding is left to whoever displays them;
- UTF-8 without `\u` escapes, two-space indent, `\n` line endings and a final newline;
- `generated_at` passed in by the caller (UTC, ISO 8601 with `Z`), never read from the
  clock inside the exporter.

So a scheduled rebuild with no new matches changes only `generated_at`, and a new
matchday's diff shows exactly the figures that moved. Golden-file tests compare the
2026-12-03 snapshot's export byte for byte, and a determinism test exports twice, once
with shuffled input.

### The schemas are the single source of truth for types

`schemas/index.schema.json` and `schemas/league.schema.json` (JSON Schema Draft
2020-12) are generated from the export models and committed at the repo root, where
every workspace member can reach them. Regenerate them with
`uv run gg-tracker schemas`.

- A drift test fails if the committed schemas differ from what the models produce.
- Every exported file is validated against its schema with `jsonschema`, a dev-only
  dependency and an independent implementation, not the code that wrote the file.
- The web app's TypeScript types will be generated from these files and never edited
  by hand, and the MCP server validates against them. Python, TypeScript and the
  files therefore can't drift apart without a failing test.

## Consequences

- **Changing the data is a deliberate, reviewable act.** Changing an export model means
  regenerating the schemas and golden files, and the PR diff shows both.
- **Golden files must be checked by a person when created.** They are produced by the
  code they test. The Premier League file was reviewed against the figures pinned in
  `test_team.py` and `test_league.py` before it was committed.
- **File size.** A league file is about 35–40 KB unminified (about 160 KB for all four).
  Readability and clean diffs matter more than size at this scale. Gzip on Pages cuts
  it a lot, and minifying later wouldn't change the contract.
- **Dev dependencies:** `jsonschema` and `types-jsonschema`, both dev-only. The runtime
  package still depends only on pydantic and httpx.
- **Season scope.** One export covers one season. Earlier seasons, if added, would get
  their own folders, and the backtest summary will be added as a new file. Neither is
  a breaking change.

## Amendment 1 (2026-12-09): a CI guard for breaking changes

The original decision says when `schema_version` must go up, but nothing enforced it.
From step 2.2, `scripts/schema_guard.py` runs in `ci.yml` on every pull request. It
compares each `schemas/*.json` on the PR with the same file on the base branch, and
fails if the change is breaking and the file's `schema_version` const did not increase.

**Breaking** (needs a bump):

- a schema file or a property removed (a rename is a removal plus a new property);
- a type changed, including a value becoming nullable or no longer nullable;
- an enum narrowed, including a changed `const` (its old value is no longer allowed);
- a property becoming required: an optional one made required, or a new property
  added as required. Files written to the old schema would not have it.

**Allowed without a bump:** new optional properties (in Pydantic, a field with a
default), new `$defs`, new schema files, and changes to titles, descriptions or
defaults. The guard also fails if `schema_version` goes down or disappears.

The rule is "files valid under the old schema stay valid under the new one, and no
field a reader relies on disappears or changes type". It is checked structurally,
following `$ref`s and nullable `anyOf`s the way Pydantic writes them, with no extra
dependency.

### Consequences of the amendment

- **New export fields need a default** to count as additive. A new field without
  one is required in the schema, so it needs a bump. In practice: add it with a
  default, or bump on purpose.
- **Known gaps, allowed on purpose:** an enum widened (a new league code, say) or a
  required field made optional passes. Old files still validate, but a reader that
  switches over every enum value or assumes the field is present could break. Review
  these by hand; the PR diff of `schemas/` shows them.
- **`additionalProperties: false` vs "readers ignore unknown fields".** The schemas
  reject unknown properties, so a reader that validates live data against a *pinned
  old copy* of a schema would reject an additive change. The web app (Stage 3) uses
  generated TypeScript types and doesn't validate at runtime, so extra fields are
  harmless there, and `update-data.yml` validates with the schemas from the same
  commit that built the data. The MCP
  server (Stage 4) ships separately, so it must validate leniently, for example by
  allowing extra properties or by checking only `schema_version`. This is to be
  decided in its ADR.

## Amendment 2 (2026-12-10): producers strict, consumers ignore unknown fields

Amendment 1 left open how a reader that ships separately from the data should validate.
The MCP server ([ADR-0011](0011-mcp-server-design.md)) is the first, so the rule is now:

- **Producers are strict.** The export models keep `extra="forbid"`, and the schemas
  keep `additionalProperties: false`. The exporter can't write a field the contract
  doesn't declare, and CI validates published files against the schemas from the same
  commit.
- **Consumers ignore unknown fields.** A reader that may be older than the data checks
  `schema_version` first and refuses any other version with a clear message. It then
  validates with the same models while ignoring unknown fields, at any depth. In
  Python: `Model.model_validate(data, extra="ignore")`. No second "lenient" copy of the
  models is needed. A missing or mistyped *known* field is still an error.
- **Additive changes stay additive for readers.** New optional fields need no bump,
  as amendment 1 says, and older readers keep working. Breaking changes still bump
  `schema_version`.

### Consequences of amendment 2

- A test in `apps/mcp` adds unknown fields at the top level and nested three deep. It
  checks that the reader parses the file to the same result, and that the exporter's
  strict models still reject it.
- Unknown *values* are not covered. A new enum member (for example a league code)
  still breaks older readers. That gap was already listed in amendment 1.
- The web app is unaffected: it doesn't validate at runtime, and it ships with the data.

---

*Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. This is descriptive statistics, not betting advice. If you bet, only stake
what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).*
