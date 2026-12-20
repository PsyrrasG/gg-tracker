import { describe, expect, it } from "vitest";
import { SORTABLE_IDS } from "./columns.tsx";
import { compareText, DEFAULT_SORTING, orUndefined, parseSort, sortToSearch } from "./sorting.ts";

const params = (query: string) => new URLSearchParams(query);

describe("parseSort", () => {
  it("reads a valid sort from the query", () => {
    expect(parseSort(params("sort=all.gg_pct&dir=desc"), SORTABLE_IDS)).toEqual([
      { id: "all.gg_pct", desc: true },
    ]);
    expect(parseSort(params("sort=home.current_run&dir=asc"), SORTABLE_IDS)).toEqual([
      { id: "home.current_run", desc: false },
    ]);
  });

  it.each([
    "",
    "sort=all.gg_pct",
    "dir=desc",
    "sort=bogus&dir=desc",
    "sort=all.gg_pct&dir=up",
    "sort=all.last5&dir=desc", // Last 5 isn't sortable
  ])("falls back to points, high to low, for %j", (query) => {
    expect(parseSort(params(query), SORTABLE_IDS)).toBe(DEFAULT_SORTING);
  });
});

describe("sortToSearch", () => {
  it("writes sort and dir, keeping other params", () => {
    const next = sortToSearch([{ id: "away.gg_pct", desc: true }], params("x=1"));
    expect(next.toString()).toBe("x=1&sort=away.gg_pct&dir=desc");
  });

  it("removes the params for the default sort, so plain links stay plain", () => {
    expect(sortToSearch(DEFAULT_SORTING, params("sort=all.gg_pct&dir=desc")).toString()).toBe("");
    expect(sortToSearch([], params("sort=all.gg_pct&dir=asc&x=1")).toString()).toBe("x=1");
  });

  it("keeps Team A→Z in the URL, now that it isn't the default", () => {
    const next = sortToSearch([{ id: "team", desc: false }], params(""));
    expect(next.toString()).toBe("sort=team&dir=asc");
  });

  it("round-trips every sortable column in both directions", () => {
    for (const id of SORTABLE_IDS) {
      for (const desc of [false, true]) {
        if (id === "points" && desc) continue; // the default: no params
        const sorting = [{ id, desc }];
        expect(parseSort(sortToSearch(sorting, params("")), SORTABLE_IDS)).toEqual(sorting);
      }
    }
  });
});

describe("helpers", () => {
  it("lists sortable columns with stable ids", () => {
    expect(SORTABLE_IDS).toContain("team");
    expect(SORTABLE_IDS).toContain("points");
    expect(SORTABLE_IDS).toContain("home.wins");
    expect(SORTABLE_IDS).toContain("all.current_run");
    expect(SORTABLE_IDS).toContain("away.no_concede_streak");
    expect(SORTABLE_IDS).toContain("last_match");
    expect(SORTABLE_IDS).not.toContain("home.last5");
  });

  it("maps missing numbers to undefined so they sort last", () => {
    expect(orUndefined(null)).toBeUndefined();
    expect(orUndefined(0)).toBe(0);
  });

  it("compares team names ignoring case and accents", () => {
    expect(compareText("atlético", "Athletic")).toBeGreaterThan(0);
    expect(compareText("Alavés", "alaves")).toBe(0);
  });
});
