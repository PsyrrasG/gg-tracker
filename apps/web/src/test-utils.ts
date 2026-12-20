import { readFileSync } from "node:fs";
import path from "node:path";
import { vi } from "vitest";
import { DEV_DATA_DIR, DEV_FINDINGS_FILE, DEV_FIXTURES_FILE } from "../vite.config.ts";

/** A golden file (the Python tests' expected export) as text. findings.json is the
 * real 16-season file and fixtures.json the CLI's golden file, as the dev server serves them. */
export function golden(file: string): string {
  if (file === "findings.json") return readFileSync(DEV_FINDINGS_FILE, "utf8");
  if (file === "fixtures.json") return readFileSync(DEV_FIXTURES_FILE, "utf8");
  return readFileSync(path.join(DEV_DATA_DIR, file), "utf8");
}

/** Make `fetch` answer every request with this body and status. Returns the mock. */
export function stubFetch(body: string, status = 200) {
  const mock = vi.fn(
    async (_url: string, _init?: RequestInit) =>
      new Response(body, { status, headers: { "Content-Type": "application/json" } }),
  );
  vi.stubGlobal("fetch", mock);
  return mock;
}

/**
 * Make `fetch` serve the golden files by path (".../data/leagues/E0.json"), 404 otherwise.
 * `overrides` replaces some files' text, e.g. to serve older data.
 */
export function stubGoldenFetch(overrides: Record<string, string> = {}) {
  const mock = vi.fn(async (url: string, _init?: RequestInit) => {
    const file = url.split("/data/")[1];
    try {
      if (!file) throw new Error("not a data URL");
      return new Response(overrides[file] ?? golden(file), {
        headers: { "Content-Type": "application/json" },
      });
    } catch {
      return new Response("Not found", { status: 404 });
    }
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

/** The golden league file, parsed. */
export function goldenLeague(code: string): import("./types/generated.ts").LeagueFile {
  return JSON.parse(golden(`leagues/${code}.json`));
}

/** The real 16-season findings.json, parsed. */
export function goldenFindings(): import("./types/generated.ts").FindingsFile {
  return JSON.parse(golden("findings.json"));
}

/** The golden matches file, parsed. */
export function goldenMatches(code: string): import("./types/generated.ts").MatchesFile {
  return JSON.parse(golden(`matches/${code}.json`));
}

/** The golden fixtures.json, parsed. */
export function goldenFixtures(): import("./types/generated.ts").FixturesFile {
  return JSON.parse(golden("fixtures.json"));
}
