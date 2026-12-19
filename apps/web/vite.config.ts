/// <reference types="vitest/config" />
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

/** Served under GitHub Pages at https://<owner>.github.io/gg-tracker/ (ADR-0007). */
const BASE = "/gg-tracker/";

const here = path.dirname(fileURLToPath(import.meta.url));

/** The golden export the Python tests pin (ADR-0005): the site's data in development. */
export const DEV_DATA_DIR = path.resolve(
  here,
  "../../packages/gg-tracker-stats/tests/fixtures/expected",
);

/**
 * findings.json for development: the real 16-season file the Python slow test pins.
 * It lives apart from DEV_DATA_DIR, whose files must all come out of one season's build.
 */
export const DEV_FINDINGS_FILE = path.resolve(
  here,
  "../../packages/gg-tracker-stats/tests/fixtures/expected_findings/findings-1011-2526.json",
);

/**
 * fixtures.json for development: the golden file the Python CLI test pins (ADR-0015).
 * Its window is the weekend of 18-21 Dec 2026: in real time the page shows those
 * fixtures until then, and the "no fixtures in this window" state after.
 */
export const DEV_FIXTURES_FILE = path.resolve(
  here,
  "../../packages/gg-tracker-stats/tests/fixtures/expected_fixtures/fixtures.json",
);

/** Files served from outside DEV_DATA_DIR, by request path. */
/** Where the site reads its data: the same path in development and on Pages. */
export const DATA_PREFIX = `${BASE}data/`;

/** Files served from outside DEV_DATA_DIR, by request path. */
export const DEV_SPECIAL_FILES: Record<string, string> = {
  [`${DATA_PREFIX}findings.json`]: DEV_FINDINGS_FILE,
  [`${DATA_PREFIX}fixtures.json`]: DEV_FIXTURES_FILE,
};

/**
 * Map a request path under `${BASE}data/` to a file in `root`, or null if it is not a
 * data request or would escape `root` (for example `..` or an encoded `%2e%2e`).
 */
export function resolveDataPath(urlPath: string, root: string): string | null {
  const prefix = DATA_PREFIX;
  if (!urlPath.startsWith(prefix)) return null;
  let relative: string;
  try {
    relative = decodeURIComponent(urlPath.slice(prefix.length));
  } catch {
    return null;
  }
  if (!relative.endsWith(".json") || relative.includes("\0")) return null;
  const file = path.resolve(root, relative);
  return file.startsWith(root + path.sep) ? file : null;
}

/**
 * Dev server only: serve the golden JSON at `${BASE}data/`. Never part of a build, so
 * fixtures never reach dist/. In production the Pages deploy puts the `data` branch
 * there (ADR-0006).
 */
function devData(root: string = DEV_DATA_DIR): Plugin {
  return {
    name: "gg-tracker-dev-data",
    apply: "serve",
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const urlPath = (req.url ?? "").split("?")[0] ?? "";
        if (!urlPath.startsWith(DATA_PREFIX)) return next();
        const file = DEV_SPECIAL_FILES[urlPath] ?? resolveDataPath(urlPath, root);
        const notFound = () => {
          res.statusCode = 404;
          res.end("Not found");
        };
        if (file === null) return notFound();
        readFile(file).then((body) => {
          res.setHeader("Content-Type", "application/json; charset=utf-8");
          res.setHeader("Cache-Control", "no-store");
          res.end(body);
        }, notFound);
      });
    },
  };
}

export default defineConfig({
  base: BASE,
  plugins: [react(), tailwindcss(), devData()],
  test: {
    environment: "jsdom",
    // Pages that show local times (fixtures) render in one known zone in every test.
    env: { TZ: "Europe/London" },
    setupFiles: ["src/test-setup.ts"],
    include: ["src/**/*.test.{ts,tsx}", "scripts/**/*.test.ts", "*.test.ts"],
  },
});
