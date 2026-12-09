import path from "node:path";
import { describe, expect, it } from "vitest";
import config, { resolveDataPath } from "./vite.config.ts";

const root = path.resolve("/srv/fixtures");

describe("vite config", () => {
  it("serves the site under /gg-tracker/ for GitHub Pages (ADR-0007)", () => {
    expect(config.base).toBe("/gg-tracker/");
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
