import { describe, expect, it } from "vitest";
import {
  averageRun,
  formatUpdated,
  leagueGoalsPerMatch,
  leaguePct,
  MISSING,
  matchDate,
  opponentLabel,
  perMatch,
  runKey,
  scoreLabel,
  wholePct,
} from "./format.ts";
import type { LastMatch, Run } from "./types/generated.ts";

describe("format", () => {
  it("shows goals per match with one decimal", () => {
    expect(perMatch(1.5384615384615385)).toBe("1.5");
    expect(perMatch(0.7692307692307693)).toBe("0.8");
    expect(perMatch(2)).toBe("2.0");
    expect(perMatch(0)).toBe("0.0");
    expect(perMatch(null)).toBe(MISSING);
  });

  it("shows percentages as whole numbers", () => {
    expect(wholePct(38.46153846153846)).toBe("38");
    expect(wholePct(16.666666666666668)).toBe("17");
    expect(wholePct(100)).toBe("100");
    expect(wholePct(null)).toBe(MISSING);
  });

  it("gives league figures more precision than team figures", () => {
    expect(leaguePct(50.76923076923077)).toBe("50.8");
    expect(leaguePct(48.46153846153846)).toBe("48.5");
    expect(leaguePct(100)).toBe("100.0");
    expect(leagueGoalsPerMatch(2.753846153846154)).toBe("2.75");
    expect(leagueGoalsPerMatch(3)).toBe("3.00");
    expect(averageRun(1.9130434782608696)).toBe("1.9");
    expect([leaguePct(null), leagueGoalsPerMatch(null), averageRun(null)]).toEqual([
      MISSING,
      MISSING,
      MISSING,
    ]);
  });

  it("labels the last match from the team's side", () => {
    const away: LastMatch = {
      date: "2026-12-02",
      opponent: "Brentford",
      venue: "away",
      goals_for: 1,
      goals_against: 1,
    };
    expect(opponentLabel(away)).toBe("@ Brentford");
    expect(opponentLabel({ ...away, venue: "home" })).toBe("vs Brentford");
    expect(scoreLabel({ ...away, goals_for: 2, goals_against: 0 })).toBe("2–0");
  });

  it("formats the update time in UTC, and passes through what it can't parse", () => {
    expect(formatUpdated("2026-12-08T22:40:18.6Z")).toBe("8 Dec 2026, 22:40 UTC");
    expect(formatUpdated("soon")).toBe("soon");
  });
});

describe("runKey", () => {
  const run = (kind: "GG" | "NG", length: number): Run => ({ kind, length });

  it("orders GG long → GG short → NG short → NG long when sorted high to low", () => {
    const runs = [
      run("NG", 1),
      run("GG", 1),
      run("NG", 10),
      run("GG", 5),
      run("NG", 2),
      run("GG", 3),
    ];
    const sorted = [...runs].sort((a, b) => (runKey(b) ?? 0) - (runKey(a) ?? 0));
    expect(sorted.map((r) => `${r.kind} ${r.length}`)).toEqual([
      "GG 5",
      "GG 3",
      "GG 1",
      "NG 1",
      "NG 2",
      "NG 10",
    ]);
  });

  it("has no key for a missing run", () => {
    expect(runKey(null)).toBeNull();
  });
});

describe("matchDate", () => {
  it("shows weekday, day and month, in UTC", () => {
    expect(matchDate("2026-12-02")).toBe("Wed 2 Dec");
    expect(matchDate("2026-08-21")).toBe("Fri 21 Aug");
    expect(matchDate("not a date")).toBe("not a date");
  });
});
