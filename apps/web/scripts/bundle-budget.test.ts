import { readFile } from "node:fs/promises";
import { describe, expect, it } from "vitest";
import {
  BUDGET_FILE,
  compare,
  entryAssets,
  measure,
  parseBudget,
  proposeBudget,
  table,
} from "./bundle-budget.ts";

const html = `<!doctype html><html><head>
<script type="module" crossorigin src="/gg-tracker/assets/index-abc.js"></script>
<link rel="stylesheet" crossorigin href="/gg-tracker/assets/index-def.css">
<link rel="icon" href="/gg-tracker/favicon.svg">
</head></html>`;

describe("bundle budget", () => {
  it("finds the entry script and stylesheet in index.html", () => {
    expect(entryAssets(html)).toEqual(new Set(["index-abc.js", "index-def.css"]));
  });

  it("splits entry, lazy and CSS sizes", () => {
    const sizes = measure(
      [
        { file: "index-abc.js", gzipBytes: 100_000 },
        { file: "focus-x.js", gzipBytes: 90_000 },
        { file: "Chart-y.js", gzipBytes: 5_000 },
        { file: "index-def.css", gzipBytes: 4_000 },
      ],
      entryAssets(html),
    );
    expect(sizes).toEqual({
      entryJs: 100_000,
      largestLazyJs: 90_000,
      totalJs: 195_000,
      css: 4_000,
    });
  });

  it("flags only the metrics over budget", () => {
    const rows = compare(
      { entryJs: 134_001, largestLazyJs: 1_000, totalJs: 200_000, css: 6_000 },
      { entryJs: 134, largestLazyJs: 130, totalJs: 280, css: 6 },
    );
    expect(rows.filter((r) => r.over).map((r) => r.metric)).toEqual(["entryJs"]);
    expect(table(rows)).toContain("❌ over");
  });

  it("proposes today's sizes plus 10 %, rounded up", () => {
    expect(
      proposeBudget({ entryJs: 121_107, largestLazyJs: 117_557, totalJs: 253_985, css: 4_620 }),
    ).toEqual({ entryJs: 134, largestLazyJs: 130, totalJs: 280, css: 6 });
  });

  it("rejects a budget with a missing or bad metric", () => {
    expect(() => parseBudget('{"entryJs": 1, "largestLazyJs": 1, "totalJs": 1}')).toThrow(/css/);
    expect(() => parseBudget('{"entryJs": 0, "largestLazyJs": 1, "totalJs": 1, "css": 1}')).toThrow(
      /entryJs/,
    );
  });

  it("the committed budget file is valid", async () => {
    const budget = parseBudget(await readFile(BUDGET_FILE, "utf8"));
    expect(budget.totalJs).toBeGreaterThanOrEqual(budget.entryJs);
  });
});
