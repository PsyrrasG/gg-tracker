# ADR-0010: Browser end-to-end tests against a staged preview build

- **Status:** Accepted
- **Date:** 2026-12-10

> Related: [ADR-0006](0006-data-branch.md) (data branch and staging),
> [ADR-0007](0007-hash-routing.md) (hash routing).

## Context

Vitest and Testing Library cover components and pages in jsdom, with the routes mounted
in a memory router. That leaves gaps that only a real browser shows: the hash router
and `base` path in a production build, lazy chunks loading, `<title>` hoisting, and
accessibility problems that depend on layout and computed styles (colour contrast,
names of controls).

The production site reads `/gg-tracker/data/`, which `pages.yml` fills by copying the
`data` branch into `dist/data/` with `scripts/stage_site_data.py`. In development a Vite
middleware serves the golden fixtures at the same path, but only for `vite` (dev), not
for `vite preview`.

## Decision

- Add **`@playwright/test`** and **`@axe-core/playwright`** as dev-only dependencies
  of `apps/web`. Tests live in `apps/web/e2e/*.spec.ts`. They run in Chromium only.
- `pnpm e2e` builds the site into `dist-e2e/`, then `e2e/stage-fixtures.ts` makes a
  throwaway "data checkout" from the golden fixtures (plus the 16-season findings
  file as `findings.json`). It copies that in with **the same `stage_site_data.py`
  the deploy uses**, so the e2e build has the same layout and checks as Pages.
  Playwright then serves it with `vite preview` on `127.0.0.1:4173`.
- Every page a test visits is scanned with axe using the **WCAG 2.1 A and AA** tags
  (`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`), and any violation fails the test.
- CI runs this as the `e2e` job in `ci.yml`. It uploads the Playwright HTML report as an
  artifact when the job fails. The owner makes `e2e` a required check.

## Consequences

- One real-browser check of the main journeys: redirect, sorting in the URL, league
  switch, team and opponent links, findings, and unknown league or team. Plus an
  accessibility gate that caught a real WCAG 2.5.3 (label in name) problem on its first
  run.
- CI gets slower by about a minute or two for the browser install. It stays within the
  free Actions tier.
- The e2e data is the golden fixture set, so the tests are deterministic. They don't
  check the live data branch; `pages.yml`'s smoke check does that.
- `stage_site_data.py` now also runs on every PR. A change that breaks staging shows up
  before deploy.
- axe can't find every accessibility problem. Keyboard use and chart summaries are
  still covered by component tests and manual checks.
