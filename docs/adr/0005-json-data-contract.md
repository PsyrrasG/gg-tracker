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
`uv run python -m gg_tracker_stats.export schemas`.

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

---

*Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. This is descriptive statistics, not betting advice. If you bet, only stake
what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).*
