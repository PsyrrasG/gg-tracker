import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { goldenLeague } from "../../test-utils.ts";
import { OverviewPanel } from "./OverviewPanel.tsx";

/** The value shown for a label in the overview's <dl>. */
function stat(label: string): string {
  const panel = screen.getByRole("region", { name: "League overview" });
  const term = within(panel).getByText(label, { selector: "dt" });
  return term.nextElementSibling?.textContent ?? "";
}

describe("OverviewPanel", () => {
  it("shows the golden Premier League figures with league precision", () => {
    const E0 = goldenLeague("E0");
    render(<OverviewPanel overview={E0.overview} />);
    const o = E0.overview;
    // Computed from the file, then pinned as literals.
    expect(stat("GG matches")).toBe(`${o.gg_pct.toFixed(1)}%`);
    expect(stat("GG matches")).toBe("50.8%");
    expect(stat("Goals per match")).toBe("2.75");
    expect(stat("Over 2.5 goals")).toBe("48.5%");
    expect(stat("Home win · draw · away win")).toBe("43% · 28% · 28%");
    expect(stat("Longest GG run")).toBe("5 (Fulham, Ipswich)");
    expect(stat("Average GG run")).toBe("1.9");
    expect(stat("Longest NG run")).toBe("10 (Brighton)");
    expect(stat("Average NG run")).toBe("1.9");
  });

  it("truncates long lists of tied teams", () => {
    render(<OverviewPanel overview={goldenLeague("D1").overview} />);
    expect(stat("Longest NG run")).toBe("3 (Ein Frankfurt, Hamburg, Paderborn +5 more)");
  });

  it("shows – for runs before any GG or NG match", () => {
    const o = goldenLeague("E0").overview;
    render(<OverviewPanel overview={{ ...o, gg_runs: null, ng_runs: null }} />);
    for (const label of ["Longest GG run", "Average GG run", "Longest NG run", "Average NG run"]) {
      expect(stat(label)).toBe("–");
    }
  });
});
