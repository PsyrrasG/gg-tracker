import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { routes } from "../routes.tsx";
import { stubGoldenFetch } from "../test-utils.ts";

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

const firstTeams = (n: number) =>
  screen
    .getAllByRole("rowheader")
    .slice(0, n)
    .map((th) => th.textContent);

describe("LeaguePage", () => {
  it("redirects / to the Premier League table", async () => {
    stubGoldenFetch();
    const router = renderAt("/");
    expect(await screen.findByRole("table")).toBeTruthy();
    expect(router.state.location.pathname).toBe("/league/E0");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Premier League 2026-27");
    const tab = screen.getByRole("link", { name: "Premier League" });
    expect(tab.getAttribute("aria-current")).toBe("page");
  });

  it("restores the sort from the URL", async () => {
    stubGoldenFetch();
    renderAt("/league/E0?sort=all.current_run&dir=desc");
    await screen.findByRole("table");
    const runTh = screen.getByRole("button", { name: "Sort by Current run (all)" }).closest("th");
    expect(runTh?.getAttribute("aria-sort")).toBe("descending");
    // Brighton's NG 10 is the longest NG run, so it's last when sorted high to low.
    expect(screen.getAllByRole("rowheader").at(-1)?.textContent).toBe("Brighton");
  });

  it("writes the sort to the URL when a header is clicked, without refetching", async () => {
    const fetchMock = stubGoldenFetch();
    const router = renderAt("/league/E0");
    await screen.findByRole("table");
    const fetches = fetchMock.mock.calls.length;
    const click = async (name: string, search: string) => {
      fireEvent.click(screen.getByRole("button", { name }));
      await waitFor(() => expect(router.state.location.search).toBe(search));
    };
    await click("Sort by GG % (home)", "?sort=home.gg_pct&dir=desc");
    await click("Sort by GG % (home)", "?sort=home.gg_pct&dir=asc");
    // Team starts A→Z, which is the default: no params.
    await click("Sort by Team", "");
    expect(firstTeams(1)).toEqual(["Arsenal"]);
    await click("Sort by Team", "?sort=team&dir=desc");
    expect(firstTeams(1)).toEqual(["Tottenham"]); // last A→Z in the snapshot
    expect(fetchMock.mock.calls.length).toBe(fetches);
  });

  it("drops sort params it doesn't understand", async () => {
    stubGoldenFetch();
    const router = renderAt("/league/E0?sort=bogus&dir=sideways");
    await screen.findByRole("table");
    await waitFor(() => expect(router.state.location.search).toBe(""));
  });

  it("keeps the sort when switching league", async () => {
    stubGoldenFetch();
    const router = renderAt("/league/E0?sort=all.gg_pct&dir=desc");
    await screen.findByRole("table");
    fireEvent.click(screen.getByRole("link", { name: "La Liga" }));
    expect(await screen.findByRole("heading", { level: 1, name: /La Liga/ })).toBeTruthy();
    expect(router.state.location.pathname).toBe("/league/SP1");
    expect(router.state.location.search).toBe("?sort=all.gg_pct&dir=desc");
    expect(screen.getByRole("link", { name: "La Liga" }).getAttribute("aria-current")).toBe("page");
  });

  it("explains an unknown league, and keeps the footer", async () => {
    stubGoldenFetch();
    renderAt("/league/XX");
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(/no league with that code/)).toBeTruthy();
    expect(within(screen.getByRole("contentinfo")).getByText(/not betting advice/)).toBeTruthy();
  });

  it("says plainly that streaks are not predictions", async () => {
    stubGoldenFetch();
    renderAt("/league/E0");
    await screen.findByRole("table");
    expect(screen.getByText(/they are not predictions/)).toBeTruthy();
  });

  it("shows the friendly error when the data is a newer version", async () => {
    const { golden, stubFetch } = await import("../test-utils.ts");
    const index = JSON.parse(golden("index.json")) as Record<string, unknown>;
    stubFetch(JSON.stringify({ ...index, schema_version: 99 }));
    renderAt("/league/E0");
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(/newer version than this page understands/)).toBeTruthy();
  });
});
