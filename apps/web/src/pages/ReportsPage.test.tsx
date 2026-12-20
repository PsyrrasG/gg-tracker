import { render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { routes } from "../routes.tsx";
import { stubFetch, stubGoldenFetch } from "../test-utils.ts";

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

describe("ReportsPage", () => {
  it("lists the reports and links to each", async () => {
    renderAt("/reports");
    expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Weekly Reports");
    expect(document.title).toBe("Weekly Reports · gg-tracker");
    const link = screen.getByRole("link", { name: /Week 50, 2026/ });
    expect(link.getAttribute("href")).toBe("/reports/2026-W50");
    expect(link.textContent).toContain("7 Dec – 13 Dec 2026");
    const nav = screen.getByRole("navigation", { name: "Site" });
    expect(
      within(nav).getByRole("link", { name: "Weekly Reports" }).getAttribute("aria-current"),
    ).toBe("page");
  });
});

describe("ReportPage", () => {
  it("renders one report with the responsible-gambling line", async () => {
    stubGoldenFetch();
    renderAt("/reports/2026-W50");
    expect(
      (await screen.findByRole("heading", { level: 1 })).textContent?.startsWith("Week 50:"),
    ).toBe(true);
    expect(document.title).toBe("Week 50, 2026 · Weekly Reports · gg-tracker");
    for (const league of ["Premier League", "La Liga", "Serie A", "Bundesliga"]) {
      expect(screen.getByRole("heading", { level: 2, name: league })).toBeTruthy();
    }
    expect(screen.getAllByRole("link", { name: "BeGambleAware" }).length).toBeGreaterThan(0);
  });

  it("gives each league's card the flag the league tabs use", async () => {
    stubGoldenFetch();
    renderAt("/reports/2026-W50");
    const flags = [];
    for (const name of ["Premier League", "La Liga", "Serie A", "Bundesliga"]) {
      const heading = await screen.findByRole("heading", { level: 2, name });
      expect(heading.closest("section")).not.toBeNull();
      flags.push(heading.querySelector("svg")?.getAttribute("data-icon"));
    }
    expect(flags).toEqual(["eng", "esp", "ita", "ger"]);
  });

  it("still shows the report, without flags, when index.json can't be loaded", async () => {
    stubFetch("Not found", 404);
    renderAt("/reports/2026-W50");
    const heading = await screen.findByRole("heading", { level: 2, name: "Serie A" });
    expect(heading.querySelector("svg")).toBeNull();
  });

  it("says when there's no report for a week", async () => {
    renderAt("/reports/2026-W01");
    expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Report Not Found");
    expect(screen.getByRole("link", { name: "See all weekly reports" })).toBeTruthy();
  });
});
