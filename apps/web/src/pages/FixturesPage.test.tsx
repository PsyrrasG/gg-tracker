import { fireEvent, render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { routes } from "../routes.tsx";
import { golden, goldenFixtures, stubGoldenFetch } from "../test-utils.ts";

// The golden fixtures.json: the weekend of Fri 18 to Mon 21 Dec 2026. Tests run in
// Europe/London (vite.config.ts), so UTC kick-offs show as they are.
const SATURDAY_NOON = new Date("2026-12-19T12:00:00Z");

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

/** Serve the golden files, with fixtures.json replaced (a body, or a status). */
function stubWithFixtures(fixtures: string | number) {
  const mock = vi.fn(async (url: string) => {
    const file = url.split("/data/")[1] ?? "";
    if (file === "fixtures.json") {
      return typeof fixtures === "number"
        ? new Response("", { status: fixtures })
        : new Response(fixtures);
    }
    try {
      return new Response(golden(file));
    } catch {
      return new Response("Not found", { status: 404 });
    }
  });
  vi.stubGlobal("fetch", mock);
}

const findTable = () => screen.findByRole("table", { name: /Premier League fixtures/ });

/** Text of every cell in a body row, header cell included, left to right. */
function cellTexts(row: HTMLElement): string[] {
  return Array.from(row.querySelectorAll("td, th")).map((c) => c.textContent?.trim() ?? "");
}

/** The fixture rows of the table (not the date rows). */
function fixtureRows(table: HTMLElement): HTMLElement[] {
  return within(table)
    .getAllByRole("row")
    .filter((r) => within(r).queryAllByRole("cell").length > 0);
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(SATURDAY_NOON);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("FixturesPage", () => {
  it("redirects #/fixtures to the Premier League and marks the nav item", async () => {
    stubGoldenFetch();
    const router = renderAt("/fixtures");
    await findTable();
    expect(router.state.location.pathname).toBe("/fixtures/E0");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "Premier League Fixtures 2026-27",
    );
    const site = screen.getByRole("navigation", { name: "Site" });
    expect(within(site).getByRole("link", { name: "Fixtures" }).getAttribute("aria-current")).toBe(
      "page",
    );
    const tabs = screen.getByRole("navigation", { name: "Leagues" });
    expect(within(tabs).getByRole("link", { name: "La Liga" }).getAttribute("href")).toBe(
      "/fixtures/SP1",
    );
  });

  it("sets the title and description", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    await findTable();
    expect(document.title).toBe("Premier League Fixtures · gg-tracker");
    expect(document.head.querySelector<HTMLMetaElement>('meta[name="description"]')?.content).toBe(
      "This window's Premier League fixtures with both teams' GG/NG, goals and recent results. Descriptive statistics, not betting advice.",
    );
  });

  it("names the window and the time zone, and credits the source", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    await findTable();
    expect(
      screen.getByText(/^Weekend \(Fri–Mon\), Fri 18 – Mon 21 December · kick-off times/),
    ).toBeTruthy();
    expect(screen.getByText(/kick-off times in your time zone \(Europe\/London\)/)).toBeTruthy();
    expect(screen.getByText(/publishes schedules with a delay/)).toBeTruthy();
    const footer = screen.getByRole("contentinfo");
    expect(within(footer).getByRole("link", { name: "football-data.org" })).toBeTruthy();
    expect(within(footer).getByRole("link", { name: "BeGambleAware" })).toBeTruthy();
  });

  it("has two header rows with scoped group and column headers", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const table = await findTable();
    const [groupRow, columnRow] = within(table).getAllByRole("row");
    if (!groupRow || !columnRow) throw new Error("missing header rows");
    const groups = within(groupRow).getAllByRole("columnheader");
    expect(groups.map((th) => th.textContent)).toEqual([
      "Matches, home team",
      "home team, Overall",
      "home team, Home",
      "Fixture, with its date and kick-off time",
      "away team, Away",
      "away team, Overall",
      "Matches, away team",
    ]);
    const colgroups = groups.filter((th) => th.getAttribute("scope") === "colgroup");
    expect(colgroups.map((th) => th.getAttribute("colspan"))).toEqual(["4", "4", "4", "4"]);
    // The visible label: the first text, or the first line of a Last 5 header.
    const names = within(columnRow)
      .getAllByRole("columnheader")
      .map((th) =>
        th.firstChild?.nodeType === Node.TEXT_NODE
          ? th.firstChild.textContent
          : th.firstChild?.firstChild?.textContent,
      );
    expect(names).toEqual([
      ...["For", "Against", "Run", "Last 5", "For", "Against", "Run", "Last 5"],
      ...["Last 5", "Run", "Against", "For", "Last 5", "Run", "Against", "For"],
    ]);
    for (const th of within(columnRow).getAllByRole("columnheader")) {
      expect(th.getAttribute("scope")).toBe("col");
    }
  });

  it("draws a line between every column and under both header rows", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const table = await findTable();
    const headerRows = Array.from(table.querySelectorAll("thead tr"));
    expect(headerRows).toHaveLength(2);
    for (const tr of headerRows) expect(tr.className).toContain("border-b-slate-300");
    const row = within(table).getByRole("rowheader", { name: /Man City vs Man United/ })
      .parentElement as HTMLElement;
    const [first, ...rest] = Array.from(row.querySelectorAll("td"));
    expect(first?.className).not.toMatch(/border-l/);
    for (const td of rest) expect(td.className).toMatch(/border-[lr]/);
  });

  it("centres every header and cell, horizontally and vertically", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const table = await findTable();
    const centre = within(table).getByRole("rowheader", { name: /Man City vs Man United/ });
    const cells = Array.from(centre.parentElement?.querySelectorAll("td") ?? []);
    expect(cells).toHaveLength(18);
    for (const el of [...cells, centre, ...within(table).getAllByRole("columnheader")]) {
      expect(el.className).toContain("text-center");
      expect(el.className).toContain("align-middle");
    }
    for (const td of cells) expect(td.className).toContain("tabular-nums");
  });

  it("puts the kick-off in a tooltip and in the match cell's accessible name", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const table = await findTable();
    const cell = within(table).getByRole("rowheader", {
      name: /^Saturday 19 December, 12:30,\s*Man City\s+vs\s+Man United$/,
    });
    // No visible time: only the sr-only text carries it.
    expect(cell.querySelector("time")).toBeNull();
    expect(screen.queryByTestId("kickoff-tooltip")).toBeNull();

    fireEvent.focus(cell);
    const tooltip = screen.getByTestId("kickoff-tooltip");
    expect(tooltip.textContent).toBe("Man City vs Man United Saturday 19 December, 12:30");
    expect(tooltip.getAttribute("aria-hidden")).toBe("true");
    fireEvent.keyDown(cell, { key: "Escape" });
    expect(screen.queryByTestId("kickoff-tooltip")).toBeNull();

    fireEvent.mouseEnter(cell);
    expect(screen.getByTestId("kickoff-tooltip")).toBeTruthy();
    fireEvent.mouseLeave(cell);
    expect(screen.queryByTestId("kickoff-tooltip")).toBeNull();

    fireEvent.click(cell); // a tap
    expect(screen.getByTestId("kickoff-tooltip")).toBeTruthy();
    expect(cell.tabIndex).toBe(0);
  });

  it("links team names without an underline in the table, with one in the cards", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const table = await findTable();
    const inTable = within(table).getByRole("link", { name: "Man City" });
    expect(inTable.className).not.toContain("underline");
    expect(inTable.className).toContain("truncate");
    expect(inTable.className).toContain("focus-visible:outline-2");
    const card = screen.getByRole("article", { name: /^Man City vs Man United/ });
    expect(within(card).getByRole("link", { name: "Man City" }).className).toContain("underline");
  });

  it("keeps a postponed fixture's status visible", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const table = await findTable();
    const cell = within(table).getByRole("rowheader", { name: /Everton vs Fulham/ });
    expect(within(cell).getByText("Postponed")).toBeTruthy();
  });

  it("keeps every fixture row one line high, with tight padding", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const rows = fixtureRows(await findTable());
    expect(rows).toHaveLength(4);
    for (const row of rows) {
      expect(row.className).toContain("h-10");
      for (const cell of within(row).getAllByRole("cell"))
        expect(cell.className).toMatch(/py-1\.5.*whitespace-nowrap/);
      const match = within(row).getAllByRole("rowheader")[0];
      expect(match?.className).toContain("whitespace-nowrap");
    }
  });

  it("says each Last 5 direction, the arrow pointing at the newest result", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const table = await findTable();
    const columnRow = within(table).getAllByRole("row")[1];
    if (!columnRow) throw new Error("missing column row");
    const last5 = within(columnRow)
      .getAllByRole("columnheader")
      .filter((th) => th.textContent?.startsWith("Last 5"));
    expect(last5.map((th) => th.querySelector('[aria-hidden="true"]')?.textContent)).toEqual([
      "Old → New",
      "Old → New",
      "New ← Old",
      "New ← Old",
    ]);
    expect(last5.map((th) => th.textContent)).toEqual([
      "Last 5Old → New, oldest first (home team, Last 5 GG/NG, overall)",
      "Last 5Old → New, oldest first (home team, Last 5 GG/NG, at home)",
      "Last 5New ← Old, newest first (away team, Last 5 GG/NG, away)",
      "Last 5New ← Old, newest first (away team, Last 5 GG/NG, overall)",
    ]);
  });

  it("has no date rows: each fixture's row header names its date, earliest first", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const table = await findTable();
    const groupHeaders = within(table)
      .getAllByRole("rowheader")
      .filter((th) => th.getAttribute("scope") === "rowgroup");
    expect(groupHeaders).toHaveLength(0);
    // One body per day, split by a line.
    const bodies = table.querySelectorAll("tbody");
    expect(bodies).toHaveLength(3);
    for (const body of bodies) expect(body.className).toContain("border-t-2");
    const fixtures = fixtureRows(table).map(
      (row) => within(row).getAllByRole("rowheader")[0]?.textContent,
    );
    expect(fixtures).toEqual([
      "Saturday 19 December, 12:30, Man City vs Man United",
      "Saturday 19 December, 15:00, Liverpool vs Tottenham",
      "Sunday 20 December, 14:00 (provisional), Nott'm Forest vs Brighton",
      "Monday 21 December, postponed, Everton vs FulhamPostponed",
    ]);
  });

  it("mirrors the row with the newest result nearest the centre", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const [row] = fixtureRows(await findTable());
    if (!row) throw new Error("no rows");
    // Man City: all 13 matches, 2.0 for; home last 5 stored NG GG NG GG GG.
    // Man United: away last 5 stored GG NG NG GG GG.
    const cells = cellTexts(row);
    expect(cells).toHaveLength(19);
    expect(cells[0]).toBe("13");
    expect(cells[1]).toBe("2.0");
    expect(cells[9]).toBe("Saturday 19 December, 12:30, Man City vs Man United");
    expect(cells[18]).toBe("13");

    const lists = within(row).getAllByRole("list");
    const labels = lists.map((l) => l.getAttribute("aria-label"));
    // Left: overall, then home, oldest first. Right: away, then overall, newest first.
    expect(labels[1]).toBe("Last 5, oldest first: GG, GG, NG, GG, NG");
    expect(labels[2]).toBe("Last 5, newest first: GG, NG, NG, GG, GG");
    const chips = (i: number) =>
      Array.from(lists[i]?.querySelectorAll("li") ?? []).map((li) => li.textContent);
    // Newest home result (NG, stored first) is the last chip on the left, next to the
    // centre; newest away result (GG, stored first) is the first chip on the right.
    expect(chips(1)).toEqual(["GG", "GG", "NG", "GG", "NG"]);
    expect(chips(2)).toEqual(["GG", "NG", "NG", "GG", "GG"]);
  });

  it("links team names to their team pages", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const table = await findTable();
    const links = within(table).getAllByRole("link", { name: "Man City" });
    expect(links[0]?.getAttribute("href")).toBe("/league/E0/team/man-city");
  });

  it("shows – for a team missing from the league file, without failing", async () => {
    const file = goldenFixtures();
    const e0 = file.competitions[0];
    if (!e0?.fixtures[0]) throw new Error("golden E0 fixtures missing");
    e0.fixtures[0].away = { league: "E0", slug: "promoted-fc", name: "Promoted FC" };
    stubWithFixtures(JSON.stringify(file));
    renderAt("/fixtures/E0");
    const [row] = fixtureRows(await findTable());
    if (!row) throw new Error("no rows");
    const cells = cellTexts(row);
    expect(cells.slice(10, 18)).toEqual(["–", "–", "–", "–", "–", "–", "–", "–"]);
    expect(cells[18]).toBe("–");
    expect(cells[0]).toBe("13"); // the home side is unaffected
    expect(within(row).queryByRole("link", { name: "Promoted FC" })).toBeNull();
    expect(within(row).getByText("Promoted FC")).toBeTruthy();
  });

  it("hides fixtures that kicked off more than three hours ago", async () => {
    vi.setSystemTime(new Date("2026-12-19T15:31:00Z")); // City kicked off 12:30
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    const rows = fixtureRows(await findTable());
    expect(rows.map((r) => within(r).getAllByRole("rowheader")[0]?.textContent)).toEqual([
      "Saturday 19 December, 15:00, Liverpool vs Tottenham",
      "Sunday 20 December, 14:00 (provisional), Nott'm Forest vs Brighton",
      "Monday 21 December, postponed, Everton vs FulhamPostponed",
    ]);
  });

  it("also renders cards for narrow screens with the same figures", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    await findTable();
    const card = screen.getByRole("article", { name: "Man City vs Man United, 12:30" });
    expect(within(card).getByRole("heading", { level: 3 }).textContent).toBe(
      "Man City vs Man United",
    );
    const lists = within(card)
      .getAllByRole("list")
      .map((l) => l.getAttribute("aria-label"))
      .filter((label) => label?.startsWith("Last 5"));
    expect(lists).toEqual([
      "Last 5, oldest first: NG, GG, GG, GG, NG", // City overall (stored NG GG GG GG NG)
      "Last 5, oldest first: GG, GG, NG, GG, NG", // City home
      "Last 5, newest first: GG, NG, NG, GG, NG", // United overall
      "Last 5, newest first: GG, NG, NG, GG, GG", // United away
    ]);
    const labels = within(card)
      .getAllByRole("term")
      .filter((dt) => dt.textContent?.startsWith("Last 5"))
      .map((dt) => dt.querySelector('[aria-hidden="true"]')?.textContent);
    expect(labels).toEqual([" · Old → New", " · Old → New", " · New ← Old", " · New ← Old"]);
    // The cards keep their date headings, and show Matches but no Pos.
    expect(screen.getByRole("heading", { level: 2, name: "Saturday 19 December" })).toBeTruthy();
    const terms = within(card)
      .getAllByRole("term")
      .map((dt) => dt.textContent);
    expect(terms).toContain("Matches (Matches played)");
    expect(terms.some((t) => t?.startsWith("Pos"))).toBe(false);
  });

  it("says when a league has no fixtures in the window, naming it", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/I1");
    expect(
      await screen.findByText(
        "No Serie A fixtures in this window: weekend (Fri–Mon), Fri 18 – Mon 21 December.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("says 'no more' once every fixture in the window is over", async () => {
    vi.setSystemTime(new Date("2026-12-22T09:00:00Z"));
    stubGoldenFetch();
    renderAt("/fixtures/E0");
    expect(
      await screen.findByText(/^No more Premier League fixtures in this window: weekend/),
    ).toBeTruthy();
  });

  it("shows a friendly note while fixtures.json isn't published (404)", async () => {
    stubWithFixtures(404);
    renderAt("/fixtures/SP1");
    expect(
      await screen.findByText(
        "No fixtures published yet. They appear here after a scheduled data update.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("navigation", { name: "Leagues" })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("La Liga Fixtures 2026-27");
  });

  it("shows the error view for other failures", async () => {
    stubWithFixtures(500);
    renderAt("/fixtures/E0");
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByText(/isn't available right now/)).toBeTruthy();
  });

  it("shows 'league not found' for an unknown code", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/XX");
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(document.title).toBe("League Not Found · gg-tracker");
  });
});
