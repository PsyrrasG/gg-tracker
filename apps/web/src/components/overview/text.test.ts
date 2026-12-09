import { describe, expect, it } from "vitest";
import { goldenLeague } from "../../test-utils.ts";
import type { MatchdayStats } from "../../types/generated.ts";
import { chartSummary, holdersLabel, matchdayList, tooltipLines } from "./text.ts";

const E0 = goldenLeague("E0");
const SP1 = goldenLeague("SP1");
const D1 = goldenLeague("D1");

const day = (
  matchday: number,
  gg_pct: number,
  extra: Partial<MatchdayStats> = {},
): MatchdayStats => ({
  matchday,
  matches: 10,
  gg: Math.round(gg_pct / 10),
  gg_pct,
  teams_done: 20,
  teams: 20,
  complete: true,
  ...extra,
});

describe("holdersLabel", () => {
  it.each([
    [[], ""],
    [["Brighton"], "Brighton"],
    [["Fulham", "Ipswich"], "Fulham, Ipswich"],
    [["A", "B", "C"], "A, B, C"],
    [["A", "B", "C", "D"], "A, B, C +1 more"],
  ])("names up to three teams: %j", (holders, expected) => {
    expect(holdersLabel(holders)).toBe(expected);
  });

  it("truncates the eight Bundesliga teams tied on the longest NG run", () => {
    const holders = D1.overview.ng_runs?.holders ?? [];
    expect(holders).toHaveLength(8);
    expect(holdersLabel(holders)).toBe("Ein Frankfurt, Hamburg, Paderborn +5 more");
  });
});

describe("matchdayList", () => {
  it.each([
    [[4], "matchday 4"],
    [[8, 9], "matchdays 8 and 9"],
    [[4, 9, 11], "matchdays 4, 9 and 11"],
    [[1, 2, 3, 4], "4 matchdays"],
  ])("%j → %s", (numbers, expected) => {
    expect(matchdayList(numbers)).toBe(expected);
  });
});

describe("chartSummary", () => {
  it("summarises the golden Premier League season", () => {
    expect(chartSummary(E0.gg_by_matchday, E0.overview.gg_pct)).toBe(
      "GG % by matchday, 13 matchdays: lowest 30% (matchdays 8 and 9), highest 80% " +
        "(matchday 6), season average 50.8%.",
    );
  });

  it("names La Liga's incomplete matchdays 14 and 15", () => {
    expect(chartSummary(SP1.gg_by_matchday, SP1.overview.gg_pct)).toBe(
      "GG % by matchday, 15 matchdays: lowest 30% (matchday 12), highest 80% " +
        "(matchdays 5 and 14), season average 57.4%. Matchdays 14 and 15 are not complete yet.",
    );
  });

  it("handles one matchday, one incomplete, and none at all", () => {
    expect(chartSummary([day(1, 40, { complete: false, teams_done: 6 })], 40)).toBe(
      "GG % by matchday, 1 matchday: lowest 40% (matchday 1), highest 40% (matchday 1), " +
        "season average 40.0%. Matchday 1 is not complete yet.",
    );
    expect(chartSummary([], 0)).toBe("GG % by matchday: no matches have been played yet.");
  });
});

describe("tooltipLines", () => {
  it("describes a complete matchday in one line", () => {
    const md13 = SP1.gg_by_matchday.find((d) => d.matchday === 13) as MatchdayStats;
    expect(tooltipLines(md13)).toEqual(["Matchday 13: 60% GG (6 of 10 matches)"]);
  });

  it("adds how many teams have played an incomplete matchday", () => {
    const [md14, md15] = SP1.gg_by_matchday.slice(-2) as [MatchdayStats, MatchdayStats];
    expect(tooltipLines(md14)).toEqual([
      "Matchday 14: 80% GG (8 of 10 matches)",
      "Not complete: 18 of 20 teams have played it",
    ]);
    expect(tooltipLines(md15)).toEqual([
      "Matchday 15: 50% GG (1 of 2 matches)",
      "Not complete: 4 of 20 teams have played it",
    ]);
  });

  it("uses the singular for one match", () => {
    expect(tooltipLines(day(3, 100, { matches: 1, gg: 1 }))[0]).toBe(
      "Matchday 3: 100% GG (1 of 1 match)",
    );
  });
});
