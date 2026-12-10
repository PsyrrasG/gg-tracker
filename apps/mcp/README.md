# gg-tracker-mcp

A read-only [MCP](https://modelcontextprotocol.io/) server for
[gg-tracker](https://psyrrasg.github.io/gg-tracker/). It gives Claude and other MCP
clients descriptive GG/NG and goals statistics for the current season of the Premier
League, La Liga, Serie A and Bundesliga.

It reads gg-tracker's published JSON (`https://psyrrasg.github.io/gg-tracker/data/`)
and nothing else. It has no file writes, no shell and no other network access. The
design is in [ADR-0011](https://github.com/PsyrrasG/gg-tracker/blob/main/docs/adr/0011-mcp-server-design.md).

## Tools

| Tool | What it returns |
|---|---|
| `list_leagues` | Season, league codes (E0, SP1, I1, D1), matches played, data update time |
| `league_overview(league)` | GG %, goals per match, over 2.5 %, home/draw/away %, longest and average GG/NG runs |
| `team_stats(league, team)` | All/home/away goals, GG %, current GG/NG run, last 5, matches without scoring/conceding, last match |
| `screen_teams(league, …)` | Teams meeting thresholds: goals for/against per match, GG %, current run, droughts; all/home/away |
| `gg_by_matchday(league)` | GG % for each matchday so far |
| `team_results(league, team, last_n)` | A team's results, newest first |
| `findings()` | Summary of "Is a goal ever due?": streaks don't predict goals; season averages carry some signal |

Resources: `gg-tracker://leagues/{code}/overview` and `gg-tracker://findings`.

Team names follow football-data.co.uk ("Man City", "Nott'm Forest", "Ath Madrid"), but
common long forms work too ("Manchester City", "Tottenham Hotspur", "AC Milan"). An
unknown or ambiguous name returns "Did you mean …" suggestions ("Manchester" suggests
Man City and Man United); a team is never guessed.

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which provides
`uvx`. MCP clients start the server for you, so you only register it.

**Claude Code:**

```sh
claude mcp add gg-tracker -- uvx gg-tracker-mcp
```

Check it with `/mcp`, then ask, for example, "Which Serie A teams average 2+ goals per
match at home?"

**Claude Desktop:** add this to `claude_desktop_config.json` (Settings, Developer, Edit
Config), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "gg-tracker": {
      "command": "uvx",
      "args": ["gg-tracker-mcp"]
    }
  }
}
```

If Claude Desktop can't find `uvx`, use its full path (`which uvx`).

`uvx gg-tracker-mcp --version` prints the installed version. Requires Python 3.13 or
later; uv downloads it if needed.

## Development

From a clone of [the repo](https://github.com/PsyrrasG/gg-tracker):

```sh
uv sync
uv run gg-tracker-mcp          # stdio; an MCP client normally starts this for you
```

The repo's `.mcp.json` registers this local copy as `gg-tracker` for Claude Code. To use
a clone from elsewhere:

```sh
claude mcp add gg-tracker -- uv run --directory /path/to/gg-tracker gg-tracker-mcp
```

### MCP Inspector

```sh
npx @modelcontextprotocol/inspector@2.18.0 uv run --directory /path/to/gg-tracker gg-tracker-mcp
```

This starts the server over stdio and opens the Inspector's local web UI. Connect, list
the tools and call one (for example `team_stats` with `league` E0 and `team` "Arsenal"),
or read the `gg-tracker://findings` resource.

### Local data (development)

`GG_TRACKER_DATA_URL` points the server at a local copy instead of the live site. It
accepts only `http(s)://localhost` or `http(s)://127.0.0.1`, a `file://` URL, or a
directory:

```sh
GG_TRACKER_DATA_URL=packages/gg-tracker-stats/tests/fixtures/expected uv run gg-tracker-mcp
GG_TRACKER_DATA_URL=http://localhost:5173/gg-tracker/data/ uv run gg-tracker-mcp   # pnpm dev
```

Any other value stops the server with an error. Tool arguments can never change the
source.

### Tests

```sh
uv run pytest apps/mcp
```

The tool tests run against the golden fixtures (no network), and an in-memory MCP
client session lists and calls every tool.

## Data and responsible gambling

Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks.

This is descriptive statistics, not betting advice. Runs, streaks and droughts
describe past matches; they don't predict the next one, and no team is ever "due". If
you bet, only stake what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).
