# gg-tracker

GG/NG and goals statistics for the Premier League, La Liga, Serie A and Bundesliga,
updated three times a week. It's a static site with no backend.

**Live site: https://psyrrasg.github.io/gg-tracker/**

[![The Premier League page: league overview, GG % by matchday chart and the team table](docs/images/site.png)](https://psyrrasg.github.io/gg-tracker/)

## What it is

- **Per team:** home and away goals for and against per match, current GG/NG runs
  (GG = both teams scored, NG = at least one didn't), the last 5 results, matches in a
  row without scoring or conceding, and every result of the season on a team page.
- **Per league:** GG %, goals per match, over 2.5 %, home win, draw and away win shares,
  the longest and average GG and NG runs, and GG % by matchday.
- **Findings:** a backtest of the "a goal is due" idea over every completed season
  since 2010-11.

Everything is descriptive: it shows what happened, not what will happen.

## The headline finding

We tested whether a team that has just failed to score is "due" a goal. Over 16
completed seasons of all four leagues, a team's recent blanks, clean sheets or NG runs
made no useful difference to what happened next. Simple season averages, by
contrast, carried some signal. See the full results, with their limits, on
[**Is a goal ever "due"?**](https://psyrrasg.github.io/gg-tracker/#/findings).

## Use it from your AI assistant

[gg-tracker-mcp](https://pypi.org/project/gg-tracker-mcp/) is a read-only
[MCP](https://modelcontextprotocol.io/) server. It lets Claude, or any other MCP client,
answer questions such as "How have Arsenal done at home this season?" or "Which
Bundesliga teams average 2+ goals per match?" from the same data as the site. It only
reads gg-tracker's published JSON. It can't write files, run commands or reach any other
site.

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which provides
`uvx` and downloads Python 3.13 if needed.

**Claude Code:**

```sh
claude mcp add gg-tracker -- uvx gg-tracker-mcp
```

**Claude Desktop:** add this to `claude_desktop_config.json` (Settings, Developer, Edit
Config), then restart Claude Desktop. If it can't find `uvx`, use the full path from
`which uvx`.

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

**What the tools do:**

| Tool | What it returns |
|---|---|
| `list_leagues` | The season, the four leagues and when the data was last updated |
| `league_overview` | A league's GG %, goals per match, over 2.5 %, results split and GG/NG runs |
| `team_stats` | One team's all/home/away goals, GG %, current run, last 5 and droughts |
| `team_results` | One team's results this season, newest first |
| `screen_teams` | Teams that meet thresholds (goals per match, GG %, runs, droughts) |
| `gg_by_matchday` | GG % for each matchday so far |
| `findings` | The backtest: streaks don't predict goals; season averages carry some signal |

The tools describe what has happened. They never call a team "due" a goal. Details are
in [apps/mcp/README.md](apps/mcp/README.md). The match data comes from
[football-data.co.uk](https://www.football-data.co.uk/), used with thanks.

## Architecture

```mermaid
flowchart LR
    FD["football-data.co.uk<br/>season CSVs"] --> UD
    subgraph GA["GitHub Actions"]
        UD["update-data.yml<br/>Mon, Tue, Fri<br/>fetch → build → validate"]
        PG["pages.yml<br/>build site + stage data"]
    end
    UD -- "commit only on real changes" --> DB[("data branch<br/>static JSON")]
    UD -- "workflow_call" --> PG
    DB --> PG
    PG --> SITE["GitHub Pages<br/>React site"]
    SITE -. "public JSON over HTTPS" .-> MCP["MCP server<br/>gg-tracker-mcp (stdio)<br/>read-only tools"]
    MCP --> CL["Claude / MCP clients"]
```

There is no always-on server. A Python stats engine (`gg-tracker build`) turns the
CSVs into versioned static JSON. The JSON lives on an orphan `data` branch
([ADR-0006](docs/adr/0006-data-branch.md)), and the Pages deploy copies it next to the
site. The Pydantic models are the single source of truth for that JSON: JSON Schema
is exported from them, and the site's TypeScript types are generated from the schema
([ADR-0005](docs/adr/0005-json-data-contract.md)). A read-only MCP server,
[`gg-tracker-mcp`](apps/mcp/README.md), reads the same public JSON so Claude can answer
questions with these figures ([ADR-0011](docs/adr/0011-mcp-server-design.md)).

## Tech stack

| Part | Stack |
|---|---|
| Stats engine (`packages/gg-tracker-stats`) | Python 3.13, uv, Pydantic v2, httpx, Typer; pytest + Hypothesis; ruff, mypy `--strict` |
| Site (`apps/web`) | React, TypeScript (strict), Vite, React Router (hash routing), TanStack Table, Recharts, Tailwind v4; Biome; Vitest + Testing Library; Playwright + axe for e2e and accessibility |
| Pipeline | GitHub Actions (pinned actions, minimal per-job permissions), orphan `data` branch, GitHub Pages |
| MCP server (`apps/mcp`) | Python, official `mcp` SDK (v2 `MCPServer`), stdio, read-only; httpx; tolerant reader of the published JSON |

CI checks lint, types, unit and property tests, a schema-drift guard, a gzip bundle
budget, and browser end-to-end tests with a WCAG 2.1 AA scan
([ADR-0010](docs/adr/0010-e2e-tests.md)).

## How it was built with Claude Code

The project is built with [Claude Code](https://claude.com/claude-code), in small PRs,
one stage at a time:

- [`CLAUDE.md`](CLAUDE.md) holds the always-loaded context: the honesty principle,
  conventions, commands and working rules (plan first, tests with every change, ask
  before adding a dependency).
- `.claude/` holds the committed permissions, plus hooks that block risky shell commands
  and auto-format Python. A pinned Playwright MCP, limited to the local dev server, is
  used for visual checks.
- The [dev log](docs/how-this-was-built.md) records each step: what was built, how
  Claude Code was used, and what went wrong.
- The [Architecture Decision Records](docs/adr/) record the decisions.
- The [roadmap](docs/ROADMAP.md) is the stage-by-stage plan.

## Run it locally

You need [uv](https://docs.astral.sh/uv/), Node (version in `.node-version`) and pnpm
(version in `package.json`).

```sh
# Python: stats engine and CLI
uv sync
uv run pytest
uv run gg-tracker fetch --seasons 2627     # caches CSVs in data/raw/
uv run gg-tracker build --out site-data    # writes the static JSON

# Web: serves the golden fixture data at /gg-tracker/data/
pnpm install
pnpm dev                                   # http://localhost:5173/gg-tracker/
pnpm test && pnpm build && pnpm --filter gg-tracker-web size

# MCP server (stdio; see apps/mcp/README.md for Claude Code and MCP Inspector)
uv run gg-tracker-mcp

# End-to-end + accessibility (first time: pnpm --filter gg-tracker-web exec playwright install chromium)
pnpm e2e
```

See the command table in [`CLAUDE.md`](CLAUDE.md#commands) for more.

## Data

Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. The CSVs are downloaded politely: they are cached, fetched with timeouts
and a generic User-Agent, and refreshed only three times a week.

## Responsible gambling

gg-tracker shows descriptive statistics, not betting advice. Past results, streaks and
runs do not tell you what will happen next, and no team is ever "due". If you bet, only
stake what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).

## License

[MIT](LICENSE)
