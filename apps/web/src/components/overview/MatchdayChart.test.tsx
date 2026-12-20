import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { goldenLeague } from "../../test-utils.ts";
import { MatchdayChart } from "./MatchdayChart.tsx";
import { chartSummary } from "./text.ts";

const E0 = goldenLeague("E0");
const SP1 = goldenLeague("SP1");

function renderChart(code: "E0" | "SP1") {
  const league = code === "E0" ? E0 : SP1;
  return render(<MatchdayChart days={league.gg_by_matchday} seasonPct={league.overview.gg_pct} />);
}

function dataRows(): string[][] {
  const table = screen.getByRole("table", { name: "GG % by matchday" });
  return within(table)
    .getAllByRole("row")
    .slice(1)
    .map((row) => Array.from(row.children, (cell) => cell.textContent ?? ""));
}

describe("MatchdayChart", () => {
  it("is an image to screen readers, labelled with the summary, and focusable", () => {
    renderChart("SP1");
    const img = screen.getByRole("img", {
      name: chartSummary(SP1.gg_by_matchday, SP1.overview.gg_pct),
    });
    expect(img.tagName.toLowerCase()).toBe("svg");
    expect(img.getAttribute("tabindex")).toBe("0");
  });

  it("hatches exactly the incomplete matchdays' bars", () => {
    const { container } = renderChart("SP1");
    const bars = container.querySelectorAll(".recharts-bar-rectangle path");
    expect(bars).toHaveLength(15);
    const hatched = Array.from(bars).filter((bar) =>
      bar.getAttribute("fill")?.startsWith("url(#hatch"),
    );
    expect(hatched).toHaveLength(2);
    // The rest are solid blue, and the stripes are the same blue.
    const blue = "var(--color-sky-600)";
    const solid = Array.from(bars).filter((bar) => bar.getAttribute("fill") === blue);
    expect(solid).toHaveLength(13);
    const stripes = Array.from(container.querySelectorAll("pattern"), (pattern) =>
      pattern.lastElementChild?.getAttribute("fill"),
    );
    expect(stripes).toEqual([blue, blue]); // the chart and its legend
  });

  it("lists every matchday in the Show Data table", () => {
    renderChart("SP1");
    const details = screen.getByText("Show Data").closest("details");
    expect(details?.open).toBe(false);
    const rows = dataRows();
    expect(rows).toHaveLength(15);
    expect(rows[0]).toEqual(["1", "38%", "3", "8", "20 of 20"]);
    expect(rows.slice(-2)).toEqual([
      ["14", "80%", "8", "10", "18 of 20 (not complete)"],
      ["15", "50%", "1", "2", "4 of 20 (not complete)"],
    ]);
  });

  it("explains the hatching only when a matchday is incomplete", () => {
    renderChart("SP1");
    expect(screen.getByText(/Not complete yet/)).toBeTruthy();
    expect(screen.getByText("Season GG % (57.4%)")).toBeTruthy();
  });

  it("has no hatching legend when every matchday is complete", () => {
    renderChart("E0");
    expect(screen.queryByText(/Not complete yet/)).toBeNull();
    expect(dataRows().every((row) => row[4] === "20 of 20")).toBe(true);
    expect(screen.getByText("Season GG % (50.8%)")).toBeTruthy();
  });

  it("says so when no matches have been played", () => {
    render(<MatchdayChart days={[]} seasonPct={0} />);
    expect(screen.getByText("No matches have been played yet.")).toBeTruthy();
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.queryByText("Show Data")).toBeNull();
  });
});
