# ADR-0007: Hash routing for the site on GitHub Pages

- **Status:** Accepted
- **Date:** 2026-12-09

> Related: [ADR-0001](0001-static-site-build-time-computation.md) (static site),
> [ADR-0006](0006-data-branch.md) (where the data lives).

## Context

The site is a single-page React app hosted on GitHub Pages as a project site at
`https://<owner>.github.io/gg-tracker/`. It will have deep links, such as a league page
or a team page, that people should be able to bookmark and share.

Pages serves only files. It has no rewrite rules, so a request for
`/gg-tracker/league/E0` returns 404, because no such file exists. It never falls back
to `index.html` the way an SPA host would. Client-side routing with real paths
therefore works only after the app has loaded, and fails on reload or on a shared link.

We considered three options:

1. **The 404.html redirect hack.** A custom `404.html` encodes the path into a query
   string and redirects to `index.html`, which rewrites the URL back. It works, but
   every deep link first gets an HTTP 404 and a redirect, which is fragile and confuses
   crawlers and link checkers.
2. **Prerender every route** into its own `index.html`. That needs a build-time
   route list (leagues × teams), adds an SSR/prerender step and dependencies, and
   still needs a fallback for routes it misses.
3. **Hash routing.** Routes live after `#`, as in `/gg-tracker/#/league/E0`. The
   browser never sends the hash to the server, so every URL loads `index.html`.

## Decision

Use React Router's `createHashRouter`, with Vite `base: '/gg-tracker/'` so asset URLs
work under the project path.

- `src/routes.tsx` defines the routes once. `main.tsx` mounts them in a hash router,
  and the tests mount the same routes in a memory router.
- Data is fetched from `${BASE_URL}data/`, which is same-origin. In development the
  Vite dev server serves the golden fixtures there. In production the Pages deploy
  copies the `data` branch there (ADR-0006).

## Consequences

- **Deep links work with no server configuration:** reloads, bookmarks and shared
  links all load `index.html`, and the router reads the hash.
- **URLs carry a `#`.** They look less clean, and search engines index the page at
  `/gg-tracker/` rather than each route. That's acceptable for a stats portfolio
  site whose content is figures that change every week.
- **In-page anchors need care.** A plain `href="#section"` would be read as a route.
  We'll use router links, or scroll in code, when we need jumps within a page.
- **Changing later:** moving to path routing (for example with a host that supports
  rewrites) would mean redirecting old `#/...` links. The route definitions
  themselves wouldn't change.

---

*Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), used
with thanks. This is descriptive statistics, not betting advice. If you bet, only stake
what you can afford to lose. For help, visit
[BeGambleAware](https://www.begambleaware.org/).*
