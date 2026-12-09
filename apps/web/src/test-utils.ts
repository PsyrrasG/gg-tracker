import { readFileSync } from "node:fs";
import path from "node:path";
import { vi } from "vitest";
import { DEV_DATA_DIR } from "../vite.config.ts";

/** A golden file (the Python tests' expected export) as text. */
export function golden(file: string): string {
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
