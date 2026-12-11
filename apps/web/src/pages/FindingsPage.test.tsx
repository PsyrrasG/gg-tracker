import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { routes } from "../routes.tsx";
import { stubFetch, stubGoldenFetch } from "../test-utils.ts";

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

describe("FindingsPage", () => {
  it("renders every section from the data", async () => {
    stubGoldenFetch();
    renderAt("/findings");
    expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe(
      'Is a goal ever "due"?',
    );
    expect(document.title).toBe('Is a goal ever "due"? · gg-tracker');
    for (const name of [
      "Team by team: what happened after a streak",
      "Picking matches: blanks against season averages",
      "Season by season",
      "What this can't tell you",
      "Responsible gambling",
    ]) {
      expect(screen.getByRole("heading", { level: 2, name })).toBeTruthy();
    }
    expect(screen.getByText(/^Short answer: no\./)).toBeTruthy();
    expect(screen.getByText(/16 completed seasons \(2010-11 to 2025-26\)/)).toBeTruthy();
    expect(screen.getByText(/19,997 matches/)).toBeTruthy();
    expect(
      screen.getByText(/the smallest group here has only/i).parentElement?.textContent,
    ).toContain("251");
    const note = screen.getByRole("heading", { name: "Responsible gambling" }).parentElement;
    const gamble = within(note as HTMLElement).getByRole("link", { name: "BeGambleAware" });
    expect(gamble.getAttribute("href")).toBe("https://www.begambleaware.org/");
  });

  it("gives every chart a summary and a data table", async () => {
    stubGoldenFetch();
    renderAt("/findings");
    await screen.findByRole("table", { name: /GG rate by season/ }, { timeout: 5000 });
    // Three team-rate charts, the rule comparison and the season chart. They load lazily,
    // so wait for all five rather than assuming they arrive with the season table.
    await waitFor(() => expect(screen.getAllByRole("img")).toHaveLength(5), { timeout: 5000 });
    const labels = screen.getAllByRole("img").map((el) => el.getAttribute("aria-label") ?? "");
    expect(labels[0]).toMatch(
      /^Teams that usually score: did they score after a blank\? 0: 81\.7%/,
    );
    expect(labels[3]).toMatch(/^GG rate of the matches each rule picked\. Every match: 53\.4%/);
    expect(labels[4]).toBe(
      "GG rate by season, 2010-11 to 2025-26: Season averages was above the baseline in 14 of 16 seasons; After a blank was above the baseline in 7 of 16 seasons.",
    );
    expect(screen.getAllByText("Show data")).toHaveLength(5);
    const table = screen.getByRole("table", { name: "GG rate of the matches each rule picked" });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(4);
    expect(rows[2]?.textContent).toContain("Season averages59.8%57.7–61.9%");
    expect(
      screen.getByRole("table", { name: /GG rate by season/ }).querySelectorAll("tbody tr"),
    ).toHaveLength(16);
  });

  it("is linked from the header and marks itself current", async () => {
    stubGoldenFetch();
    renderAt("/league/SP1");
    const leagues = await screen.findByRole("link", { name: "Leagues" });
    expect(leagues.getAttribute("aria-current")).toBe("page");
    fireEvent.click(screen.getByRole("link", { name: "Is a goal ever due?" }));
    await screen.findByRole("heading", { level: 1, name: 'Is a goal ever "due"?' });
    expect(
      screen.getByRole("link", { name: "Is a goal ever due?" }).getAttribute("aria-current"),
    ).toBe("page");
    expect(screen.getByRole("link", { name: "Leagues" }).getAttribute("aria-current")).toBeNull();
  });

  it("says so kindly when findings.json isn't published yet", async () => {
    stubFetch("Not found", 404);
    renderAt("/findings");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("hasn't been published yet");
  });
});
