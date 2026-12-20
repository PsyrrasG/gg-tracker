import { fireEvent, render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { routes } from "../routes.tsx";
import { goldenLeague, stubGoldenFetch } from "../test-utils.ts";

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

const resultsTable = () => screen.findByRole("table", { name: /results, newest first/ });

describe("TeamPage", () => {
  it("shows the team's figures, results and the honesty note", async () => {
    stubGoldenFetch();
    renderAt("/league/E0/team/arsenal");
    expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Arsenal");
    expect(document.title).toBe("Arsenal · Premier League · gg-tracker");
    expect(
      document.head.querySelector<HTMLMetaElement>('meta[name="description"]')?.content,
    ).toContain("Arsenal in the Premier League 2026-27");
    // The league line starts with the league's flag, so match the paragraph's text.
    const line = screen.getByText((_, el) =>
      el?.tagName === "P"
        ? /^Premier League 2026-27 · 13 matches/.test(el.textContent ?? "")
        : false,
    );
    expect(line.querySelector("svg")?.dataset.icon).toBe("eng");

    const figures = screen.getByRole("table", { name: /all, home and away figures/ });
    const headers = within(figures)
      .getAllByRole("columnheader")
      .map((th) => th.textContent);
    expect(headers).toEqual(["Measure", "All", "Home", "Away"]);
    const arsenal = goldenLeague("E0").teams.find((t) => t.team === "Arsenal");
    const matchesRow = within(figures).getByRole("row", { name: /^Matches/ });
    expect(
      within(matchesRow)
        .getAllByRole("cell")
        .map((td) => td.textContent),
    ).toEqual(
      ["all", "home", "away"].map((v) => String(arsenal?.[v as "all" | "home" | "away"].matches)),
    );

    expect(screen.getByText(/don't make a goal "due"/)).toBeTruthy();
    expect(screen.getByRole("link", { name: /every completed season/ }).getAttribute("href")).toBe(
      "/findings",
    );
  });

  it("lists results newest first, with Arsenal's last 5 matching the league file", async () => {
    stubGoldenFetch();
    renderAt("/league/E0/team/arsenal");
    const table = await resultsTable();
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(13);
    expect(rows[0]?.textContent).toContain("Wed 2 Dec");
    expect(within(rows[0] as HTMLElement).getByText("Away")).toBeTruthy();
    expect(within(rows[0] as HTMLElement).getByRole("link").textContent).toBe("Brentford");
    expect(rows[0]?.textContent).toContain("1–1");

    const chips = rows.slice(0, 5).map((row) => row.lastElementChild?.textContent);
    const arsenal = goldenLeague("E0").teams.find((t) => t.team === "Arsenal");
    expect(chips).toEqual(arsenal?.all.last5);
  });

  it("links opponents to their own team page", async () => {
    stubGoldenFetch();
    const router = renderAt("/league/E0/team/arsenal");
    const table = await resultsTable();
    fireEvent.click(within(table).getAllByRole("link", { name: "Brentford" })[0] as HTMLElement);
    expect(await screen.findByRole("heading", { level: 1, name: "Brentford" })).toBeTruthy();
    expect(router.state.location.pathname).toBe("/league/E0/team/brentford");
  });

  it("goes back to the league table", async () => {
    stubGoldenFetch();
    const router = renderAt("/league/D1/team/mgladbach");
    expect(await screen.findByRole("heading", { level: 1, name: "M'gladbach" })).toBeTruthy();
    fireEvent.click(screen.getByRole("link", { name: /Bundesliga Table/ }));
    await screen.findByRole("table", { name: /teams, sorted by/ });
    expect(router.state.location.pathname).toBe("/league/D1");
  });

  it("is reached from the team table, by name", async () => {
    stubGoldenFetch();
    const router = renderAt("/league/E0");
    const teamTable = await screen.findByRole("table", { name: /teams, sorted by/ });
    fireEvent.click(within(teamTable).getByRole("link", { name: "Nott'm Forest" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Nott'm Forest" })).toBeTruthy();
    expect(router.state.location.pathname).toBe("/league/E0/team/nottm-forest");
    expect(screen.getByRole("link", { name: "League Tables" }).getAttribute("aria-current")).toBe(
      "page",
    );
  });

  it("says so kindly when there's no such team", async () => {
    stubGoldenFetch();
    renderAt("/league/SP1/team/arsenal");
    expect(await screen.findByRole("heading", { level: 1, name: "Team Not Found" })).toBeTruthy();
    expect(document.title).toBe("Team Not Found · La Liga · gg-tracker");
    expect(screen.getByText(/no team at “arsenal” in the La Liga 2026-27/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "See Every La Liga Team" }).getAttribute("href")).toBe(
      "/league/SP1",
    );
  });
});
