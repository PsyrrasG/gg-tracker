import { describe, expect, it } from "vitest";
import { goldenLeague, goldenMatches } from "../../test-utils.ts";
import { teamResults } from "./results.ts";

describe("teamResults", () => {
  it("gives Arsenal's matches newest first, from Arsenal's side", () => {
    const results = teamResults(goldenMatches("E0").matches, "arsenal");
    expect(results).toHaveLength(13);
    expect(results[0]).toEqual({
      date: "2026-12-02",
      kickoff: "20:15",
      matchday: 13,
      venue: "away",
      opponent: { slug: "brentford", name: "Brentford" },
      goalsFor: 1,
      goalsAgainst: 1,
      outcome: "GG",
    });
    expect(results.at(-1)?.opponent.name).toBe("Coventry");
    expect(results.at(-1)?.goalsFor).toBe(3);
  });

  it("agrees with every team's last 5 and match counts in the league file", () => {
    for (const code of ["E0", "SP1", "I1", "D1"]) {
      const { matches } = goldenMatches(code);
      for (const team of goldenLeague(code).teams) {
        const results = teamResults(matches, team.slug ?? "");
        const label = `${code} ${team.team}`;
        expect(results.length, label).toBe(team.all.matches);
        expect(
          results.slice(0, 5).map((r) => r.outcome),
          label,
        ).toEqual(team.all.last5);
        const home = results.filter((r) => r.venue === "home");
        const away = results.filter((r) => r.venue === "away");
        expect(
          home.slice(0, 5).map((r) => r.outcome),
          label,
        ).toEqual(team.home.last5);
        expect(
          away.slice(0, 5).map((r) => r.outcome),
          label,
        ).toEqual(team.away.last5);
        expect(results[0]?.date, label).toBe(team.last_match.date);
      }
    }
  });

  it("is empty for a slug that isn't in the file", () => {
    expect(teamResults(goldenMatches("E0").matches, "nobody")).toEqual([]);
  });
});
