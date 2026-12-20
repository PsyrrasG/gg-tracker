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

/** The team table, once loaded (the chart's "Show Data" table is another one). */
const findTeamTable = () => screen.findByRole("table", { name: /teams, sorted by/ });

/** Team names in table order. */
const teamRows = () =>
  within(screen.getByRole("table", { name: /teams, sorted by/ })).getAllByRole("rowheader");

const firstTeams = (n: number) =>
  teamRows()
    .slice(0, n)
    .map((th) => th.textContent);

describe("LeaguePage", () => {
  it("redirects / to the Premier League Table", async () => {
    stubGoldenFetch();
    const router = renderAt("/");
    expect(await findTeamTable()).toBeTruthy();
    expect(router.state.location.pathname).toBe("/league/E0");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "Premier League Table 2026-27",
    );
    expect(document.title).toBe("Premier League · League Tables · gg-tracker");
    expect(
      document.head.querySelector<HTMLMetaElement>('meta[name="description"]')?.content,
    ).toContain("Premier League 2026-27: GG/NG rates");
    const tab = screen.getByRole("link", { name: "Premier League" });
    expect(tab.getAttribute("aria-current")).toBe("page");
  });

  it("restores the sort from the URL", async () => {
    stubGoldenFetch();
    renderAt("/league/E0?sort=all.current_run&dir=desc");
    await findTeamTable();
    const runTh = screen.getByRole("button", { name: "Sort by Current Run (all)" }).closest("th");
    expect(runTh?.getAttribute("aria-sort")).toBe("descending");
    // Brighton's NG 10 is the longest NG run, so it's last when sorted high to low.
    expect(teamRows().at(-1)?.textContent).toBe("Brighton");
  });

  it("writes the sort to the URL when a header is clicked, without refetching", async () => {
    const fetchMock = stubGoldenFetch();
    const router = renderAt("/league/E0");
    await findTeamTable();
    const fetches = fetchMock.mock.calls.length;
    const click = async (name: string, search: string) => {
      fireEvent.click(screen.getByRole("button", { name }));
      await waitFor(() => expect(router.state.location.search).toBe(search));
    };
    await click("Sort by GG % (home)", "?sort=home.gg_pct&dir=desc");
    await click("Sort by GG % (home)", "?sort=home.gg_pct&dir=asc");
    await click("Sort by Team", "?sort=team&dir=asc");
    expect(firstTeams(1)).toEqual(["Arsenal"]);
    await click("Sort by Team", "?sort=team&dir=desc");
    expect(firstTeams(1)).toEqual(["Tottenham"]); // last A→Z in the snapshot
    // Points, high to low, is the default: no params.
    await click("Sort by P: Points", "");
    expect(firstTeams(2)).toEqual(["Arsenal", "Man City"]);
    expect(fetchMock.mock.calls.length).toBe(fetches);
  });

  it("drops sort params it doesn't understand", async () => {
    stubGoldenFetch();
    const router = renderAt("/league/E0?sort=bogus&dir=sideways&view=left");
    await findTeamTable();
    await waitFor(() => expect(router.state.location.search).toBe(""));
  });

  it("keeps the sort when switching league", async () => {
    stubGoldenFetch();
    const router = renderAt("/league/E0?sort=all.gg_pct&dir=desc");
    await findTeamTable();
    fireEvent.click(screen.getByRole("link", { name: "La Liga" }));
    expect(await screen.findByRole("heading", { level: 1, name: /La Liga/ })).toBeTruthy();
    expect(router.state.location.pathname).toBe("/league/SP1");
    expect(router.state.location.search).toBe("?sort=all.gg_pct&dir=desc");
    expect(screen.getByRole("link", { name: "La Liga" }).getAttribute("aria-current")).toBe("page");
  });

  it("switches between all groups and one, in the URL, keeping the sort", async () => {
    stubGoldenFetch();
    const router = renderAt("/league/E0?sort=all.wins&dir=desc");
    await findTeamTable();
    const button = (name: string) => screen.getByRole("button", { name });
    expect(button("All Groups").getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(button("Home"));
    await waitFor(() =>
      expect(router.state.location.search).toBe("?sort=all.wins&dir=desc&view=home"),
    );
    expect(button("Home").getAttribute("aria-pressed")).toBe("true");
    expect(button("All Groups").getAttribute("aria-pressed")).toBe("false");
    expect(screen.queryByRole("columnheader", { name: "Away" })).toBeNull();
    fireEvent.click(screen.getByRole("link", { name: "La Liga" }));
    expect(await screen.findByRole("heading", { level: 1, name: /La Liga/ })).toBeTruthy();
    expect(router.state.location.search).toBe("?sort=all.wins&dir=desc&view=home");
    fireEvent.click(button("All Groups"));
    await waitFor(() => expect(router.state.location.search).toBe("?sort=all.wins&dir=desc"));
  });

  it("explains the order under the table, only while it is sorted by points", async () => {
    stubGoldenFetch();
    renderAt("/league/E0");
    await findTeamTable();
    const note = screen.getByText(/Official tables may differ/);
    expect(note.textContent).toBe(
      "Sorted by points, then goal difference and goals scored. " +
        "Official tables may differ (head-to-head tie-breaks, point deductions).",
    );
    fireEvent.click(screen.getByRole("button", { name: "Sort by Team" }));
    await waitFor(() =>
      expect(screen.getByText(/Official tables may differ/).textContent).toBe(
        "Official tables may differ (head-to-head tie-breaks, point deductions).",
      ),
    );
  });

  it("has no points note for data from before points were added", async () => {
    const { golden } = await import("../test-utils.ts");
    const league = JSON.parse(golden("leagues/E0.json")) as {
      teams: { all: Record<string, unknown> }[];
    };
    for (const team of league.teams) delete team.all.points;
    stubGoldenFetch({ "leagues/E0.json": JSON.stringify(league) });
    renderAt("/league/E0");
    await findTeamTable();
    expect(screen.queryByText(/Official tables may differ/)).toBeNull();
  });

  it("explains an unknown league, and keeps the footer", async () => {
    stubGoldenFetch();
    renderAt("/league/XX");
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(/no league with that code/)).toBeTruthy();
    expect(document.title).toBe("League Not Found · gg-tracker");
    expect(within(screen.getByRole("contentinfo")).getByText(/not betting advice/)).toBeTruthy();
  });

  it("shows the league overview and matchday chart above the team table", async () => {
    stubGoldenFetch();
    renderAt("/league/SP1");
    const table = await findTeamTable();
    const overview = screen.getByRole("region", { name: "League Overview" });
    // The chart is lazy-loaded, so wait for it.
    const chart = await screen.findByRole("region", { name: "GG % By Matchday" });
    const precedes = (a: Node, b: Node) =>
      Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
    expect(precedes(overview, chart) && precedes(chart, table)).toBe(true);
    expect(within(overview).getByText("57.4%")).toBeTruthy();
    expect(within(chart).getByRole("img").getAttribute("aria-label")).toMatch(
      /Matchdays 14 and 15 are not complete yet/,
    );
  });

  it("says plainly that streaks are not predictions", async () => {
    stubGoldenFetch();
    renderAt("/league/E0");
    await findTeamTable();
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
