import { describe, expect, it } from "vitest";
import { goldenFindings } from "../../test-utils.ts";
import type { TeamRateTable } from "../../types/generated.ts";
import {
  barSummary,
  overlaps,
  ruleRows,
  seasonSummary,
  seasonsAbove,
  type TableWording,
  tableRows,
  takeaway,
  verdict,
} from "./text.ts";

const SCORE: TableWording = {
  subject: "teams scored",
  afterNone: "after scoring in their last match",
  streakNoun: ["blank", "blanks"],
};
const CONCEDE: TableWording = {
  subject: "teams conceded",
  afterNone: "after conceding in their last match",
  streakNoun: ["clean sheet", "clean sheets"],
  lessReason: "a team keeping clean sheets is probably defending well",
};

/** A table with buckets 0, 1, 2+ at the given (rate, low, high). */
function table(...buckets: [number, number, number][]): TeamRateTable {
  const labels = ["0", "1", "2+"];
  return {
    condition: "c",
    outcome: "o",
    streak: "s",
    overall: { n: 300, hits: 150, rate: 0.5, interval: { low: 0.45, high: 0.55 } },
    buckets: buckets.map(([rate, low, high], i) => ({
      label: labels[i] ?? String(i),
      min: i,
      max: i === 2 ? null : i,
      n: 100,
      hits: Math.round(100 * rate),
      rate,
      interval: { low, high },
    })),
  };
}

const banned = /\bdue\b(?! way)|owed to|bound to|overdue/i;

describe("takeaway", () => {
  it("says there's no sign when every interval overlaps the 0 bucket", () => {
    const text = takeaway(table([0.8, 0.78, 0.82], [0.79, 0.75, 0.83], [0.77, 0.7, 0.84]), SCORE);
    expect(text).toBe(
      "No sign that a streak changes the chance: teams scored 80.0% of the time after scoring in their last match, and 79.0% after 1 blank, 77.0% after 2+ blanks. The 95% intervals overlap.",
    );
  });

  it("names a clear drop as the opposite of due, with its reason", () => {
    const text = takeaway(
      table([0.74, 0.73, 0.75], [0.73, 0.72, 0.75], [0.7, 0.69, 0.72]),
      CONCEDE,
    );
    expect(text).toContain(
      "After 2+ clean sheets, teams conceded less often: 70.0% against 74.0%.",
    );
    expect(text).toContain('the opposite of "due" (a team keeping clean sheets');
    expect(text).toContain("After 1 clean sheet made no clear difference.");
  });

  it("calls a clear rise a past pattern, not a prediction", () => {
    const text = takeaway(table([0.5, 0.48, 0.52], [0.6, 0.57, 0.63]), SCORE);
    expect(text).toContain("After 1 blank, teams scored more often: 60.0% against 50.0%.");
    expect(text).toContain("past pattern, not a sign that anything is owed");
  });

  it("matches the real data and never says a team is due", () => {
    const { team_rates: rates } = goldenFindings();
    expect(takeaway(rates.score_after_blanks, SCORE)).toMatch(/^No sign that a streak/);
    expect(takeaway(rates.concede_after_clean_sheets, CONCEDE)).toMatch(
      /^After 2\+ clean sheets, teams conceded less often/,
    );
    for (const t of Object.values(rates)) {
      expect(takeaway(t, SCORE).replace('"due"', "")).not.toMatch(banned);
    }
  });
});

describe("verdict", () => {
  it("on the real data: nothing points the due way, season averages help", () => {
    expect(verdict(goldenFindings())).toEqual({ due: false, averages: true });
  });

  it("flags a streak bucket clearly above its 0 bucket", () => {
    const findings = goldenFindings();
    findings.team_rates.score_after_blanks = table([0.5, 0.48, 0.52], [0.6, 0.57, 0.63]);
    expect(verdict(findings).due).toBe(true);
  });
});

describe("summaries", () => {
  it("lists each bar with its interval and count", () => {
    const rows = tableRows(goldenFindings().team_rates.score_after_blanks);
    expect(barSummary("Scoring", rows, 0.816)).toBe(
      "Scoring. 0: 81.7% (95% interval 81.0–82.4%), 9,344 of 11,441; 1: 81.5% (95% interval 79.5–83.3%), 1,372 of 1,684; 2+: 79.7% (95% interval 74.3–84.2%), 200 of 251. Overall: 81.6%.",
    );
  });

  it("counts the seasons each rule beat the baseline", () => {
    const { rules, seasons } = goldenFindings();
    const averages = rules.find((r) => r.id === "season_averages");
    expect(averages && seasonsAbove(averages)).toEqual({ above: 14, total: 16 });
    expect(seasonSummary(rules, seasons)).toMatch(
      /^GG rate by season, 2010-11 to 2025-26: Season averages was above the baseline in 14 of 16 seasons; After a blank was above the baseline in \d+ of 16 seasons\.$/,
    );
  });

  it("labels rule rows", () => {
    expect(ruleRows(goldenFindings().rules).map((r) => r.label)).toEqual([
      "Every match",
      "Season averages",
      "After a blank",
    ]);
  });

  it("checks interval overlap at the edges", () => {
    expect(overlaps({ low: 0.1, high: 0.2 }, { low: 0.2, high: 0.3 })).toBe(true);
    expect(overlaps({ low: 0.1, high: 0.2 }, { low: 0.21, high: 0.3 })).toBe(false);
  });
});
