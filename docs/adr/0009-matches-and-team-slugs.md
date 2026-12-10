# ADR-0009: Per-league matches files and team slugs

- **Status:** Accepted
- **Date:** 2026-12-10

> Related: [ADR-0003](0003-matchday-derivation.md) (matchdays),
> [ADR-0005](0005-json-data-contract.md) (data contract),
> [ADR-0007](0007-hash-routing.md) (hash routing).

## Context

Team pages need every match a team has played, and a stable URL per team. The league
files hold each team's aggregates (runs, last 5, streaks), not the matches. Team names
from football-data.co.uk contain spaces and apostrophes ("Nott'm Forest", "M'gladbach"),
which make poor URLs.

## Decision

**A new file per league, `matches/{code}.json`** (`MatchesFile`, `matches.schema.json`,
`schema_version` 1). It lists every played match of the season:
- date, and kickoff as `"HH:MM"` UK time, or `null`;
- the matchday from ADR-0003;
- home and away, each with its slug and name;
- the full-time score and `is_gg`.

Matches are sorted by date, then kickoff, then home and away team, so simultaneous
kickoffs have a fixed order whatever the CSV row order. A team plays once per kickoff,
so this never reorders a team's own matches, and no published figure changed.

- `match_matchdays` derives each match's matchday, and `gg_by_matchday` is built from
  it, so the team page and the chart always agree.
- Each league entry in `index.json` gets an optional `matches_file`, so the pipeline
  validates, publishes and stages the files like the league files.
- Both additions are optional fields, so the change is additive and the schema guard
  passes.

**A separate file, not more data in `leagues/{code}.json`.**
- League pages never need the matches, so they don't download them.
- Only team pages fetch `matches/{code}.json`: about 120 KB for a full season, around
  10 KB gzipped.

**Slugs come from Python only, and the site reads them from the JSON** (`slugs.py`):
- ASCII via Unicode NFKD, lowercase;
- apostrophes dropped (`nottm-forest`, `mgladbach`);
- any other run of non-alphanumerics becomes one hyphen;
- pattern `^[a-z0-9]+(-[a-z0-9]+)*$`, enforced in the schema.

Slugs are unique within a league. On a clash, names are taken in sorted order and later
ones get `-2`, `-3`, skipping any slug already taken. Each team in `leagues/{code}.json`
gets an optional `slug`.

**URL:** `#/league/:code/team/:slug`. A slug only has to be unique within its league,
and the league is already in the URL.

## Consequences

- Team pages are static like the rest of the site. Opponent links make the season
  browsable.
- A slug depends only on the name. If football-data.co.uk renames a team, its URL
  changes, and the old link shows a friendly "team not found" with a link to the
  table. That's acceptable for season-scoped pages.
- Data published before this change has no slugs and no matches files. Team names then
  stay plain text, and the page reports the data as not yet published until the next
  data run.
- The MCP server can later answer "show me a team's results" from the same files.
