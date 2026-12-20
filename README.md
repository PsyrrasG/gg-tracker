# gg-tracker

[![CI](https://github.com/PsyrrasG/gg-tracker/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/PsyrrasG/gg-tracker/actions/workflows/ci.yml)
[![Deploy site](https://github.com/PsyrrasG/gg-tracker/actions/workflows/pages.yml/badge.svg)](https://github.com/PsyrrasG/gg-tracker/actions/workflows/pages.yml)
[![gg-tracker-stats on PyPI](https://img.shields.io/pypi/v/gg-tracker-stats?label=gg-tracker-stats)](https://pypi.org/project/gg-tracker-stats/)
[![gg-tracker-mcp on PyPI](https://img.shields.io/pypi/v/gg-tracker-mcp?label=gg-tracker-mcp)](https://pypi.org/project/gg-tracker-mcp/)
[![License: MIT](https://img.shields.io/github/license/PsyrrasG/gg-tracker)](LICENSE)

GG/NG and goals statistics for the Premier League, La Liga, Serie A and Bundesliga:
a static site, a weekly AI-written round-up and an MCP server, all from the same
published data.

**Live site: https://psyrrasg.github.io/gg-tracker/**

[![The Premier League page: league overview, GG % by matchday chart and the start of the team table](docs/images/league-overview.png)](https://psyrrasg.github.io/gg-tracker/)

## The headline finding

Is a team that has just failed to score "due" a goal? Over 16 completed seasons of
all four leagues (19,997 matches), a team's recent blanks, clean sheets or NG runs made
no useful difference to what happened next. Simple season averages, by contrast,
carried some signal. The full results, with their limits, are on
[**Is a goal ever "due"?**](https://psyrrasg.github.io/gg-tracker/#/findings)

## Features

- **The site.** For each league: GG %, goals per match, over 2.5 %, the results split,
  the longest and average GG and NG runs, and GG % by matchday. For each team: points,
  wins, draws and losses, home and away goals for and against, current runs, the last 5
  results, matches in a row without scoring or conceding, and every result of the
  season. Results are updated twice a week, the morning after each round's window closes (Tuesday and Friday), and a
  Fixtures page shows the coming window's matches next to both teams' figures.
- **A weekly report, written by Claude.** Every Tuesday a GitHub Actions job drafts a
  short round-up of the week's results. Every number, team name and link is checked
  against the data before a pull request is opened, and a report is published only
  when the owner merges it. See the [weekly reports](https://psyrrasg.github.io/gg-tracker/#/reports).
- **An MCP server on PyPI.** [`gg-tracker-mcp`](https://pypi.org/project/gg-tracker-mcp/)
  lets Claude, or any MCP client, answer questions from the same data. It is read-only.

Everything is descriptive: it shows what happened, not what will happen.

<table>
  <tr>
    <td width="50%"><a href="docs/images/league-table.png"><img src="docs/images/league-table.png" alt="The Premier League team table, sorted by points: matches, wins, draws and losses, then goals for and against, GG %, current runs, last 5 results and matches without scoring or conceding"></a></td>
    <td width="50%"><a href="docs/images/team.png"><img src="docs/images/team.png" alt="Arsenal's team page: the season's figures split into all, home and away, and the results list"></a></td>
  </tr>
  <tr>
    <td><a href="docs/images/findings.png"><img src="docs/images/findings.png" alt="The findings page: after a blank, teams scored about as often as after scoring, with overlapping 95% intervals"></a></td>
    <td><a href="docs/images/report.png"><img src="docs/images/report.png" alt="The weekly report for week 50 of 2026, one section per league"></a></td>
  </tr>
</table>

<a href="docs/images/fixtures.png"><img src="docs/images/fixtures.png" alt="The Fixtures page: this weekend's Premier League fixtures, one row each, with the home team's overall and home figures on the left, the teams in the centre (kick-off time on hover or focus), and the away team's away and overall figures mirrored on the right"></a>

<p align="center"><img src="docs/images/league-table-mobile.png" width="260" alt="The team table on a 390 px phone screen, with the team column fixed while the table scrolls sideways"></p>

## Architecture

```mermaid
flowchart LR
    FD["football-data.co.uk<br/>season CSVs"] --> UD
    FO["football-data.org<br/>fixtures API"] --> UF
    subgraph GA["GitHub Actions"]
        UD["update-data.yml<br/>Tue, Fri 06:17 UTC<br/>fetch → build → completeness → validate"]
        UF["update-fixtures.yml<br/>Tue, Fri 07:47 UTC<br/>fetch fixtures → validate"]
        WR["weekly-report.yml<br/>Tuesdays<br/>Claude drafts (read-only)<br/>→ grounding check"]
        PG["pages.yml<br/>build site + copy data"]
    end
    UD -- "commit only on real changes" --> DB[("data branch<br/>static JSON")]
    UF -- "commit only on real changes" --> DB
    UD -- "workflow_call" --> PG
    UF -- "workflow_call" --> PG
    DB --> PG
    DB --> WR
    WR -- "pull request" --> RV{"owner reviews<br/>and merges"}
    RV --> RP["reports/*.md<br/>on main"]
    RP --> PG
    PG --> SITE["GitHub Pages<br/>React site"]
    SITE -. "public JSON over HTTPS" .-> MCP["gg-tracker-mcp<br/>(PyPI, stdio)<br/>read-only tools"]
    MCP --> CL["Claude / MCP clients"]
```

There is no always-on server.

- **Data.** A Python stats engine (`gg-tracker build`) turns the CSVs into versioned
  static JSON on an orphan `data` branch ([ADR-0006](docs/adr/0006-data-branch.md)).
  The Pages deploy copies it next to the site.
- **One contract.** Pydantic models are the single source of truth for that JSON: JSON
  Schema is exported from them, and the site's TypeScript types are generated from the
  schema ([ADR-0005](docs/adr/0005-json-data-contract.md)).
- **Weekly report.** Claude runs in a job that can't write. A separate job without AI
  checks the draft and opens the pull request
  ([ADR-0013](docs/adr/0013-weekly-report-agent.md)).
- **MCP server.** It reads the same public JSON
  ([ADR-0011](docs/adr/0011-mcp-server-design.md)).

## How it was built with Claude Code

The whole project was built with [Claude Code](https://claude.com/claude-code), in
small pull requests, one stage at a time. [`CLAUDE.md`](CLAUDE.md) gives every session
the same context: the honesty principle (streaks are never presented as predictive),
the conventions and commands, and the working rules: plan before large changes, tests
with every change, ask before adding a dependency, never commit to `main`.

Guardrails are part of the repository. `.claude/settings.json` allowlists the routine
commands and denies risky ones. A tested hook blocks `rm -rf`, force-pushes, pushes to
`main` and piping downloads to a shell, and another formats Python after each edit. A
pinned Playwright MCP, limited to the local preview, was used for visual checks,
including the screenshots above.

Claude also runs in CI, with tight limits. The weekly report agent has no shell, can
read only the data and write only its draft, and the draft must pass a deterministic grounding check before a
person reviews it. The `@claude` assistant answers only the owner, never runs on fork
pull requests, and can run only the project's tests, linters and builds
([SECURITY.md](SECURITY.md)). The MCP server's tools are measured with
[evals](evals/README.md) that grade Claude's answers against the data
([results](evals/results/)).

The [dev log](docs/how-this-was-built.md) records each step: what was built, how
Claude Code was used, and what went wrong. The
[Architecture Decision Records](docs/adr/) explain the larger choices, and the
[roadmap](docs/ROADMAP.md) has the stage-by-stage plan.

I built gg-tracker for two reasons. First, there was a "both teams to score" strategy I had wanted to test for a while: if a team that usually scores has just failed to, it's due a goal. I wanted to test it with proper data analysis rather than intuition, and the backtest over 16 seasons showed it doesn't hold up, which is exactly why it was worth checking. Second, I wanted hands-on practice with LLMs and the tooling around them: using Claude Code as a development partner, building and publishing an MCP server, and running an AI agent in production with real guardrails. I reviewed every plan and change along the way; the dev log records where I steered or overruled Claude.

## Use it from your AI assistant

[`gg-tracker-mcp`](https://pypi.org/project/gg-tracker-mcp/) is a read-only
[MCP](https://modelcontextprotocol.io/) server. Ask Claude things like "How have Arsenal
done at home this season?" or "Which Bundesliga teams average 2+ goals per match?". It
only reads gg-tracker's published JSON: it can't write files, run commands or reach
any other site.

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

| Tool | What it returns |
|---|---|
| `list_leagues` | The season, the four leagues and when the data was last updated |
| `league_overview` | A league's GG %, goals per match, over 2.5 %, results split and GG/NG runs |
| `team_stats` | One team's all/home/away goals, GG %, current run, last 5 and droughts |
| `team_results` | One team's results this season, newest first |
| `screen_teams` | Teams that meet thresholds (goals per match, GG %, runs, droughts) |
| `gg_by_matchday` | GG % for each matchday so far |
| `findings` | The backtest: streaks don't predict goals; season averages carry some signal |

The tools describe what has happened and never call a team "due" a goal. Details are
in [apps/mcp/README.md](apps/mcp/README.md).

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

The full command table is in [`CLAUDE.md`](CLAUDE.md#commands).

## Tech stack

| Part | Stack |
|---|---|
| Stats engine (`packages/gg-tracker-stats`) | Python 3.13, uv, Pydantic v2, httpx, Typer; pytest + Hypothesis; ruff, mypy `--strict` |
| Site (`apps/web`) | React, TypeScript (strict), Vite, React Router (hash routing), TanStack Table, Recharts, Tailwind v4, react-markdown; Biome; Vitest + Testing Library; Playwright + axe |
| MCP server (`apps/mcp`) | Python, official `mcp` SDK (v2 `MCPServer`), stdio, read-only; httpx; tolerant reader of the published JSON |
| Pipeline and agents | GitHub Actions (pinned actions, per-job permissions), orphan `data` branch, GitHub Pages, PyPI trusted publishing, Claude Code Action |

CI runs lint, type checks, unit and property tests, a schema-drift guard, a gzip
bundle budget, package checks, and browser end-to-end tests with a WCAG 2.1 AA scan
([ADR-0010](docs/adr/0010-e2e-tests.md)).

## Data

Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. The CSVs are downloaded politely: they are cached, fetched with timeouts
and a generic User-Agent, and refreshed only twice a week.

Upcoming fixtures come from [football-data.org](https://www.football-data.org/)'s free
API, used with thanks. Its free tier publishes schedules with a delay, so a late
kick-off change may show up late. The API is called at build time only, with a few
requests at least 7 seconds apart, and the token stays in the build environment.

## Responsible gambling

gg-tracker shows descriptive statistics, not betting advice. Past results, streaks and
runs do not tell you what will happen next, and no team is ever "due". If you bet, only
stake what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).

## License

[MIT](LICENSE)
