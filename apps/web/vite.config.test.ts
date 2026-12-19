import { existsSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { dataUrl } from "./src/data/loader.ts";
import config, { DATA_PREFIX, DEV_SPECIAL_FILES, resolveDataPath } from "./vite.config.ts";

const root = path.resolve("/srv/fixtures");

describe("vite config", () => {
  it("serves the site under /gg-tracker/ for GitHub Pages (ADR-0007)", () => {
    expect(config.base).toBe("/gg-tracker/");
  });

  it("serves dev data where the production loader looks for it", () => {
    expect(DATA_PREFIX).toBe("/gg-tracker/data/");
    expect(dataUrl("index.json", config.base)).toBe(`${DATA_PREFIX}index.json`);
  });
});

describe("dev data outside the season export", () => {
  it("serves findings.json and fixtures.json from their own golden files", () => {
    expect(Object.keys(DEV_SPECIAL_FILES).sort()).toEqual([
      `${DATA_PREFIX}findings.json`,
      `${DATA_PREFIX}fixtures.json`,
    ]);
    for (const file of Object.values(DEV_SPECIAL_FILES)) expect(existsSync(file)).toBe(true);
  });
});

describe("resolveDataPath (dev data server)", () => {
  it("maps data URLs to files in the fixtures folder", () => {
    expect(resolveDataPath("/gg-tracker/data/index.json", root)).toBe(
      path.join(root, "index.json"),
    );
    expect(resolveDataPath("/gg-tracker/data/leagues/E0.json", root)).toBe(
      path.join(root, "leagues", "E0.json"),
    );
  });

  it.each([
    "/gg-tracker/data/../../pyproject.toml",
    "/gg-tracker/data/../secret.json",
    "/gg-tracker/data/%2e%2e/%2e%2e/x.json",
    "/gg-tracker/data/leagues/%2e%2e%2f%2e%2e%2fx.json",
    "/gg-tracker/data/%zz.json",
    "/gg-tracker/data/x.json%00.png",
    "/gg-tracker/data/notes.txt",
    "/gg-tracker/data/",
    "/elsewhere/index.json",
  ])("refuses %s", (url) => {
    expect(resolveDataPath(url, root)).toBeNull();
  });
});
