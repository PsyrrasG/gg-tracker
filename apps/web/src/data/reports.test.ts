import { describe, expect, it } from "vitest";
import {
  listReports,
  loadReport,
  parseWeek,
  REPORTS,
  type ReportSources,
  weekLabel,
  weekRange,
} from "./reports.ts";

const text = (markdown: string) => () => Promise.resolve(markdown);

describe("parseWeek", () => {
  it("accepts ISO weeks and rejects anything else", () => {
    expect(parseWeek("2026-W50")).toEqual({ week: "2026-W50", year: 2026, number: 50 });
    expect(parseWeek("2026-W53")).toEqual({ week: "2026-W53", year: 2026, number: 53 });
    for (const bad of ["2027-W53", "2026-W00", "2026-W54", "2026-w50", "../2026-W50", "2026-W5"]) {
      expect(parseWeek(bad)).toBeNull();
    }
  });
});

describe("weekLabel and weekRange", () => {
  it("names the Monday-to-Sunday week", () => {
    const entry = parseWeek("2026-W50");
    expect(entry).not.toBeNull();
    if (!entry) return;
    expect(weekLabel(entry)).toBe("Week 50, 2026");
    expect(weekRange(entry)).toBe("7 Dec – 13 Dec 2026");
  });

  it("handles a week that starts in the previous year", () => {
    const entry = parseWeek("2026-W01");
    if (!entry) throw new Error("expected a week");
    expect(weekRange(entry)).toBe("29 Dec – 4 Jan 2026");
  });
});

describe("listReports and loadReport", () => {
  const sources: ReportSources = {
    "2026-W49": text("# older"),
    "2026-W51": text("# newest"),
    "2026-W50": text("# middle"),
  };

  it("lists reports newest first", () => {
    expect(listReports(sources).map((r) => r.week)).toEqual(["2026-W51", "2026-W50", "2026-W49"]);
  });

  it("loads one report, or null for an unknown or malformed week", async () => {
    expect(await loadReport("2026-W50", sources)).toEqual({
      entry: { week: "2026-W50", year: 2026, number: 50 },
      markdown: "# middle",
    });
    expect(await loadReport("2026-W52", sources)).toBeNull();
    expect(await loadReport("constructor", sources)).toBeNull();
    expect(await loadReport(undefined, sources)).toBeNull();
  });

  it("shows tests only the fixture, whatever reports are published", () => {
    expect(Object.keys(REPORTS)).toEqual(["2026-W50"]);
  });

  it("includes the fixture report outside production", async () => {
    const report = await loadReport("2026-W50", REPORTS);
    expect(report?.markdown.startsWith("# Week 50:")).toBe(true);
  });
});
