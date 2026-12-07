# ADR-0001: Static site with build-time computation (no runtime backend)

- **Status:** Accepted
- **Date:** 2026-12-07

## Context

gg-tracker publishes **descriptive** football statistics (GG/NG, goals, over 2.5, runs and
droughts) for the Premier League, La Liga, Serie A and Bundesliga. Things to weigh:

- **The data changes rarely.** The source is the free CSVs from
  [football-data.co.uk](https://www.football-data.co.uk/), which change only after
  matchdays, a few times a week at most. Every visitor sees the same numbers between
  refreshes, and nothing is personalised or computed per user.
- **There are two readers:** the React site and an MCP server that lets Claude and other
  MCP clients query the stats. Both need the same data in the same shape.
- **There are hard constraints** (see [CLAUDE.md](../../CLAUDE.md)):
  - everything runs on the owner's Claude Pro plan and the free GitHub tiers
  - no paid hosting, no paid APIs and **no always-on servers**
  - least privilege everywhere: the MCP server and any agent are read-only
- **There is one contract.** The Pydantic models are the single source of truth. JSON
  Schema is exported from them, and the site's TypeScript types are generated from that
  schema. This is why the engine, the site and the MCP server share one monorepo: a schema
  change and every consumer update can land in a single PR.

## Decision

Compute everything **at build time**, publish it as **static JSON**, and run **no
runtime backend**:

1. `gg-tracker fetch` downloads and caches the CSVs. `gg-tracker build` validates them
   through Pydantic and writes versioned JSON (with `schema_version`) plus the exported
   JSON Schema.
2. A **scheduled GitHub Actions** job runs fetch and build after matchdays and opens a
   **data PR**, so refreshed data is reviewed and merged like code. It never pushes to
   `main`.
3. The **React site** is a static build on **GitHub Pages** that reads the JSON.
4. The **MCP server** reads the same public JSON over HTTPS and exposes read-only tools.
   It has no database and no write path.

## Alternatives considered

### Live FastAPI backend

A Python API (for example FastAPI with a small database) that computes stats per request.

- **Against:**
  - It needs an always-on host, which means a paid plan or a free tier that sleeps or
    expires. That breaks the zero-cost, no-always-on-servers constraint.
  - It brings ops work: uptime, patching, a database, secrets on a server.
  - It adds attack surface (request parsing, auth decisions, a writable data store) for
    no benefit, because every visitor would get the same answers between refreshes.
- **For:** ad-hoc queries, and data that could be fresher than the schedule. We don't
  need either for weekly-changing descriptive stats.

### Serverless API

Functions (Lambda- or Workers-style) that compute or serve stats per request.

- **Against:**
  - It is cheaper than an always-on server, but adds a cloud vendor account, deploy
    credentials and cold starts.
  - Every request pays for compute even though the answers are identical between
    refreshes.
  - It still needs a build or ingest step for the CSVs, so we would run two systems
    instead of one.
- **For:** it scales to zero, and it would make per-request parameters easy. A static
  build can't offer those parameters unless the views are precomputed.

## Consequences

- **Positive:**
  - Zero running cost, with nothing to keep alive.
  - The site is fast and CDN-cached.
  - Data is versioned and reviewable: every refresh is a PR with a diff, and
    `schema_version` makes breaking changes explicit.
  - The MCP server is read-only **by construction**: there is nothing for it to write to.
  - A small security surface: no server, no database, no runtime secrets.
- **Negative:**
  - Every view must be **precomputed**, so users can't run arbitrary queries. New views
    mean new build outputs.
  - Data is only as fresh as the schedule (and the PR merge).
  - The JSON grows with leagues and seasons, so we may need to split it per league or
    season to keep page loads small.
  - A schema change needs a `schema_version` bump and regenerated TypeScript types. CI
    will enforce this (see the ROADMAP, Stage 2).
- **Escape hatch:** if live access is ever needed, the optional hosted MCP server in Docker
  (a later stage) can read the same JSON without changing this architecture.
