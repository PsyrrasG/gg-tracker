# ADR-0011: MCP server design: tools, data source and security

- **Status:** Accepted
- **Date:** 2026-12-10

> Related: [ADR-0005](0005-json-data-contract.md) (the JSON contract; amendment 2 is
> the tolerant-reader rule), [ADR-0006](0006-data-branch.md) (where the data lives),
> [ADR-0008](0008-findings.md) (findings).

## Context

Stage 4 puts gg-tracker's statistics in front of Claude and other MCP clients. The
server runs on the user's machine (stdio), started by an MCP client: first from this
repo's `.mcp.json`, later as `uvx gg-tracker-mcp` from PyPI. It has to be:

- **cheap and always-off.** No hosted service; the published JSON on GitHub Pages
  already holds everything.
- **safe to hand to a model.** A model chooses the arguments, so nothing it passes
  may choose a URL, a path or a command.
- **honest.** Tool text is read by a model that then writes for people, so the
  descriptions must not invite "due" or "tip" language (CLAUDE.md honesty principle).
- **robust to data changes.** An installed server can be older than the data it reads.

## Decision

### Package and transport

`apps/mcp` is a uv workspace member: distribution `gg-tracker-mcp`, import
`gg_tracker_mcp`, console script `gg-tracker-mcp`. It uses the official SDK (`mcp>=2.3,<3`;
in v2 FastMCP is `mcp.server.mcpserver.MCPServer`) over **stdio only**. It depends on
`gg-tracker-stats` for the export models and the `League` enum, so no type is defined
twice.

### Data source

- The source is fixed: `https://psyrrasg.github.io/gg-tracker/data/`.
- The only override is the environment variable `GG_TRACKER_DATA_URL`, for development
  and tests. It accepts `http(s)://localhost` or `http(s)://127.0.0.1` (any port and path,
  with no credentials, query or fragment), a `file://` URL on this machine, or a local
  directory. Anything else stops the server at start-up with a clear message (exit 2).
- **Tool arguments never choose the source.** The file paths (`index.json`,
  `leagues/{code}.json`, `matches/{code}.json`, `findings.json`) are built from the
  `League` enum, not from tool input or from paths inside the data. A directory source
  also checks that the resolved file stays inside the directory.
- httpx uses a 10 s timeout (5 s to connect), a generic User-Agent, no redirects (a
  redirect is an error, not a hop to another host), and a 20 MB size limit.
- An in-memory cache keeps each parsed file for **5 minutes**. The data changes at most
  three times a week, so this saves requests without serving stale data for long.
- Failures become friendly messages that say what happened and what to do. The cases are:
  the site is unreachable or timed out, it returned an HTTP error, the data isn't
  published yet, the JSON is invalid, the format doesn't match, or the data has another
  `schema_version`. Tools return them as MCP tool errors (`isError`) and resources as
  resource errors, so the model sees the message.

### Tolerant reader

The server parses files with the exporter's own strict models, but validates with
`model_validate(data, extra="ignore")` (Pydantic ≥ 2.14). That ignores unknown fields
at every level without a second set of models. `schema_version` is checked first; any
other version is refused with "update gg-tracker-mcp".

The rule, recorded as ADR-0005 amendment 2: **producers strict, consumers ignore unknown
fields.** The exporter keeps `extra="forbid"`, so it can't write a field the schema
doesn't declare. Readers accept additive changes, so an installed server keeps working
after the data gains a field. A breaking change still needs a `schema_version` bump,
and readers refuse it clearly.

### Tools

All are read-only, annotated `readOnlyHint: true`, `destructiveHint: false`,
`idempotentHint: true` and `openWorldHint: false`. Leagues are a `League` enum (E0,
SP1, I1, D1, with names in the description). Each tool has an output schema (Pydantic
models). The text content is compact JSON; the SDK's default is indented JSON, which
costs more tokens.

| Tool | Purpose |
|---|---|
| `list_leagues` | Season, league codes and names, matches, data update time |
| `league_overview(league)` | GG %, goals per match, over 2.5 %, H/D/A %, GG/NG runs |
| `team_stats(league, team)` | All/home/away figures, current run, last 5, droughts, last match |
| `screen_teams(league, venue, thresholds…, sort_by, limit)` | Teams meeting every threshold (goals for/against per match, GG %, current run kind and length, matches without scoring/conceding) |
| `gg_by_matchday(league)` | GG % per matchday, with complete flags |
| `team_results(league, team, last_n)` | Results newest first, from the team's side |
| `findings()` | "Is a goal ever due?" summary, with the same verdict logic as the site |

The provisional names in the roadmap (`gg_runs`, `compare_teams`, `backtest_summary`)
became `screen_teams`, `team_results` and `findings`. Runs are in `team_stats` and
`screen_teams`. Comparing teams is two `team_stats` calls, which a model does well.

- **Team names:** an exact name or slug wins, then the same after removing case,
  accents and punctuation. Then come common long forms mapped onto football-data.co.uk's
  abbreviations ("Manchester City" → "Man City", "Atlético Madrid" → "Ath Madrid"), and
  then a unique contained name of 3+ characters ("palace"). Anything else is an error
  with "Did you mean: …" suggestions (stdlib `difflib`), so the model asks again.
  Nothing is guessed silently.
- **Size caps:** `screen_teams` returns at most 20 rows and `team_results` at most 38.
  Every result also has a hard 20,000-character cap. On the real data the largest result
  is a few kB.
- **Resources:** `gg-tracker://leagues/{code}/overview` and `gg-tracker://findings`.
  They are JSON, the same content as the matching tools, for clients that browse
  resources.

### Honesty in text

The server instructions and descriptions say what each figure means: units,
percentages from 0 to 100, and that "GG 3" means the last 3 matches were GG. They also
say when to use each tool. They state that runs and droughts describe the past and
that this is not betting advice, and they point to `findings` whenever someone asks
whether a streak makes something "due". The league, team and screen outputs carry a
short note saying the same, and outputs credit football-data.co.uk. Tests check the
descriptions and outputs for "is due"-style claims.

## Security

- No file writes, shell, subprocesses or network beyond the one data source. The only
  outbound requests are HTTP GETs of the four fixed file kinds.
- No secrets, auth or user data. Stdio only, so nothing listens on a port.
- Inputs are validated by the SDK from the typed signatures, with Pydantic bounds on
  every number and string, before any tool runs.
- Error messages name the data site and file but never echo stack traces. The SDK
  withholds the text of unexpected exceptions.

## Consequences

- Claude Code users of this repo get the server from `.mcp.json` (`uv run --directory
  ${CLAUDE_PROJECT_DIR} gg-tracker-mcp`), reading the live site. Tool calls still ask
  for permission until the owner allows them.
- Publishing to PyPI later means publishing `gg-tracker-stats` too, or vendoring the
  export models. That decision belongs to the release step. The tolerant reader already
  makes an older installed server safe against additive data changes.
- Tool evals (Stage 4) can run the server in memory with the golden fixtures, as the
  tests do.
- Ignoring unknown *fields* doesn't cover unknown *values*. A new league code fails the
  `League` enum, so an older server would refuse `index.json` with "doesn't match the
  gg-tracker data format". Adding a league therefore needs a server release before the
  data, or a `schema_version` bump (ADR-0005 amendment 1, "Known gaps").

---

*Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. This is descriptive statistics, not betting advice. If you bet, only stake
what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).*
