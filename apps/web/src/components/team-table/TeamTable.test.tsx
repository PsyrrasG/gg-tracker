import type { SortingState } from "@tanstack/react-table";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { goldenLeague } from "../../test-utils.ts";
import type { TeamStats, VenueStats } from "../../types/generated.ts";
import { DEFAULT_SORTING } from "./sorting.ts";
import { TeamTable } from "./TeamTable.tsx";

const E0 = goldenLeague("E0");

function Harness({
  teams,
  initial = DEFAULT_SORTING,
}: {
  teams: TeamStats[];
  initial?: SortingState;
}) {
  const [sorting, setSorting] = useState(initial);
  return (
    <TeamTable
      leagueName="Premier League"
      teams={teams}
      sorting={sorting}
      onSortingChange={setSorting}
    />
  );
}

function rowFor(team: string): HTMLElement {
  const header = screen.getByRole("rowheader", { name: team });
  const row = header.closest("tr");
  if (!row) throw new Error(`no row for ${team}`);
  return row;
}

/** What each data cell should show for one venue's block of 6 (or 8) cells. */
function expectedVenue(v: VenueStats, withStreaks: boolean): string[] {
  const one = (x: number | null) => (x === null ? "–" : x.toFixed(1));
  const pct = (x: number | null) => (x === null ? "–" : String(Math.round(x)));
  const run = v.current_run ? `${v.current_run.kind} ${v.current_run.length}` : "–";
  const cells = [
    String(v.matches),
    one(v.goals_for_per_match),
    one(v.goals_against_per_match),
    pct(v.gg_pct),
    run,
    `last5:${v.last5.join(",")}`,
  ];
  return withStreaks ? [...cells, String(v.no_score_streak), String(v.no_concede_streak)] : cells;
}

/** A cell's text, with Last 5 read from its accessible list label. */
function cellText(cell: HTMLElement): string {
  const list = cell.querySelector("ol[aria-label]");
  if (list) {
    const label = list.getAttribute("aria-label") ?? "";
    return `last5:${label.split(": ")[1]?.replaceAll(" ", "") ?? ""}`;
  }
  return (cell.textContent ?? "").trim();
}

function columnTexts(columnIndex: number): string[] {
  const body = screen.getAllByRole("rowgroup")[1];
  if (!body) throw new Error("no tbody");
  return within(body)
    .getAllByRole("row")
    .map((row) => {
      const cells = within(row).getAllByRole("cell");
      return cellText(cells[columnIndex] as HTMLElement);
    });
}

function teamOrder(): string[] {
  return screen.getAllByRole("rowheader").map((th) => th.textContent ?? "");
}

describe("TeamTable with the golden Premier League file", () => {
  it.each(["Arsenal", "Brighton"])("shows %s's numbers exactly as in E0.json", (name) => {
    render(<Harness teams={E0.teams} />);
    const team = E0.teams.find((t) => t.team === name);
    if (!team) throw new Error(`${name} missing from golden file`);
    const cells = within(rowFor(name)).getAllByRole("cell").map(cellText);
    const last = team.last_match;
    const expected = [
      ...expectedVenue(team.all, false),
      String(team.all.no_score_streak),
      String(team.all.no_concede_streak),
      ...expectedVenue(team.home, true),
      ...expectedVenue(team.away, true),
      last
        ? `${last.venue === "home" ? "vs" : "@"} ${last.opponent} ${last.goals_for}–${last.goals_against}`
        : "–",
    ];
    expect(cells).toEqual(expected);
  });

  it("pins Arsenal and Brighton's key figures as literals", () => {
    render(<Harness teams={E0.teams} />);
    const arsenal = within(rowFor("Arsenal")).getAllByRole("cell").map(cellText);
    expect(arsenal.slice(0, 6)).toEqual(["13", "1.5", "0.8", "38", "GG 3", "last5:GG,GG,GG,NG,NG"]);
    expect(arsenal.at(-1)).toBe("@ Brentford 1–1");

    const brighton = within(rowFor("Brighton")).getAllByRole("cell");
    expect(brighton.slice(0, 5).map(cellText)).toEqual(["13", "2.0", "0.8", "15", "NG 10"]);
    // In A Row Without Scoring / conceding: 3 and 1, both highlighted.
    expect(brighton.slice(6, 8).map(cellText)).toEqual(["3", "1"]);
    for (const cell of brighton.slice(6, 8)) {
      expect(cell.querySelector("[data-highlight]")).not.toBeNull();
    }
    // Arsenal's 0s are not highlighted.
    const arsenalStreaks = within(rowFor("Arsenal")).getAllByRole("cell").slice(6, 8);
    for (const cell of arsenalStreaks) expect(cell.querySelector("[data-highlight]")).toBeNull();
  });

  it("has grouped, scoped headers in the brief's order", () => {
    render(<Harness teams={E0.teams} />);
    const groups = screen
      .getAllByRole("columnheader")
      .filter((th) => th.getAttribute("scope") === "colgroup");
    expect(groups.map((th) => th.textContent)).toEqual(["Overall", "Home", "Away", "Last Match"]);
    expect(groups.map((th) => th.getAttribute("colspan"))).toEqual(["8", "8", "8", "1"]);
    // Every group's streak columns use the same short labels, after a dashed line.
    const streaks = screen
      .getAllByRole("columnheader")
      .filter((th) => /^without (Scoring|Conceding)/.test(th.textContent ?? ""));
    expect(streaks).toHaveLength(6);
    const dashed = streaks.filter((th) => th.className.includes("border-dashed"));
    expect(dashed.map((th) => th.textContent?.slice(0, 15))).toEqual([
      "without Scoring",
      "without Scoring",
      "without Scoring",
    ]);
    const team = screen.getByRole("columnheader", { name: /Team/ });
    expect(team.getAttribute("scope")).toBe("col");
    expect(team.getAttribute("rowspan")).toBe("2");
    expect(screen.getAllByRole("rowheader")).toHaveLength(E0.teams.length);
    expect(screen.getByRole("region", { name: "Premier League team table" }).tabIndex).toBe(0);
  });

  it('shows a small "without" above Scoring and Conceding', () => {
    render(<Harness teams={E0.teams} />);
    const button = screen.getByRole("button", {
      name: "Sort by without Scoring: matches in a row without scoring (all)",
    });
    const small = within(button).getByText("without");
    expect(small.className).toContain("text-[10px]");
    expect(small.className).toContain("text-slate-600");
    expect(within(button).getByText("Scoring")).toBeTruthy();
    expect(screen.queryByText(/W\/o/)).toBeNull();
  });

  it("labels each Last 5 header New ← Old: newest first, as the chips show", () => {
    render(<Harness teams={E0.teams} />);
    const last5 = screen
      .getAllByRole("columnheader")
      .filter((th) => th.textContent?.startsWith("Last 5"));
    expect(last5).toHaveLength(3);
    for (const th of last5) {
      expect(th.querySelector('[aria-hidden="true"]')?.textContent).toBe("New ← Old");
      expect(th.textContent).toBe("Last 5New ← Old, newest first");
    }
    const arsenal = within(rowFor("Arsenal")).getAllByRole("list")[0];
    expect(arsenal?.getAttribute("aria-label")).toBe("Last 5, newest first: GG, GG, GG, NG, NG");
  });

  it("left-aligns every header and cell, numbers in tabular figures", () => {
    render(<Harness teams={E0.teams} />);
    for (const th of screen.getAllByRole("columnheader")) {
      expect(th.className).toContain("text-left");
      expect(th.className).not.toMatch(/text-(right|center)/);
    }
    const cells = within(rowFor("Arsenal")).getAllByRole("cell");
    for (const td of cells) expect(td.className).toContain("text-left");
    expect(cells[0]?.className).toContain("tabular-nums"); // M
  });

  it("draws a line between every column and under both header rows", () => {
    render(<Harness teams={E0.teams} />);
    const [first, ...rest] = within(rowFor("Arsenal")).getAllByRole("cell");
    // The first cell sits against the sticky team column's own edge.
    expect(first?.className).not.toMatch(/border-l/);
    for (const td of rest) expect(td.className).toMatch(/border-l/);
    const thead = screen.getByRole("table").querySelector("thead");
    const headerRows = Array.from(thead?.querySelectorAll("tr") ?? []);
    expect(headerRows).toHaveLength(2);
    for (const tr of headerRows) expect(tr.className).toContain("border-b-slate-300");
    // Group starts keep the stronger line.
    expect(screen.getByRole("columnheader", { name: "Home" }).className).toContain("border-l-2");
  });

  it("keeps the team column sticky, with one edge before the first group", () => {
    render(<Harness teams={E0.teams} />);
    const team = screen.getByRole("rowheader", { name: "Arsenal" });
    expect(team.className).toMatch(/\bsticky\b/);
    expect(team.className).toMatch(/\bleft-0\b/);
    const cells = within(rowFor("Arsenal")).getAllByRole("cell");
    // The sticky edge separates "Overall"; a border there too would double it.
    expect(cells[0]?.className).not.toMatch(/border-l-2/);
    // Thick borders start Home, Away and Last match; dashed ones come before each "without Scoring".
    expect([8, 16, 24].map((i) => cells[i]?.className.includes("border-l-2"))).toEqual([
      true,
      true,
      true,
    ]);
    expect([6, 14, 22].map((i) => cells[i]?.className.includes("border-dashed"))).toEqual([
      true,
      true,
      true,
    ]);
  });

  it("names every sort button with its visible header text (WCAG 2.5.3, label in name)", () => {
    render(<Harness teams={E0.teams} />);
    const buttons = screen.getAllByRole("button", { name: /^Sort by / });
    expect(buttons.length).toBeGreaterThan(20);
    for (const button of buttons) {
      const visible = button.textContent?.replace(/[▲▼]/g, "").trim().toLowerCase() ?? "";
      expect(visible).not.toBe("");
      expect(button.getAttribute("aria-label")?.toLowerCase()).toContain(visible);
    }
  });

  it("marks sortable headers with aria-sort and sorts with their buttons", () => {
    render(<Harness teams={E0.teams} />);
    const button = screen.getByRole("button", { name: "Sort by GG % (all)" });
    const th = button.closest("th");
    expect(th?.getAttribute("aria-sort")).toBe("none");
    expect(
      screen.getByRole("button", { name: "Sort by Team" }).closest("th")?.getAttribute("aria-sort"),
    ).toBe("ascending");
    expect(teamOrder()).toEqual(
      [...E0.teams.map((t) => t.team)].sort((a, b) => a.localeCompare(b)),
    );

    fireEvent.click(button); // first click: high to low
    expect(th?.getAttribute("aria-sort")).toBe("descending");
    const desc = E0.teams.map((t) => t.all.gg_pct ?? -1).sort((a, b) => b - a);
    expect(columnTexts(3)).toEqual(desc.map((x) => String(Math.round(x))));
    expect(screen.getByRole("table").querySelector("caption")?.textContent).toBe(
      "Premier League teams, sorted by GG % (all), high to low",
    );

    fireEvent.click(button);
    expect(th?.getAttribute("aria-sort")).toBe("ascending");
    // Last 5 can't be sorted: no button, no aria-sort.
    const last5 = screen.getAllByRole("columnheader", { name: /^Last 5/ })[0];
    expect(last5?.hasAttribute("aria-sort")).toBe(false);
    expect(last5 && within(last5).queryByRole("button")).toBeNull();
  });

  it("sorts runs GG long → NG long, and back", () => {
    render(<Harness teams={E0.teams} initial={[{ id: "all.current_run", desc: true }]} />);
    const keyOf = (text: string) => {
      const [kind, n] = text.split(" ");
      return kind === "GG" ? Number(n) : -Number(n);
    };
    const desc = columnTexts(4);
    expect(desc[0]).toBe("GG 5");
    expect(desc.at(-1)).toBe("NG 10");
    expect(desc.map(keyOf)).toEqual([...desc.map(keyOf)].sort((a, b) => b - a));

    fireEvent.click(screen.getByRole("button", { name: "Sort by Current Run (all)" }));
    const asc = columnTexts(4);
    expect(asc[0]).toBe("NG 10");
    expect(asc.at(-1)).toBe("GG 5");
  });
});

describe("TeamTable sorting edge cases", () => {
  const base = E0.teams.find((t) => t.team === "Arsenal") as TeamStats;
  const empty: VenueStats = {
    ...base.home,
    matches: 0,
    gg: 0,
    ng: 0,
    goals_for: 0,
    goals_against: 0,
    goals_for_per_match: null,
    goals_against_per_match: null,
    gg_pct: null,
    current_run: null,
    last5: [],
    no_score_streak: 0,
    no_concede_streak: 0,
  };
  const teams: TeamStats[] = [
    { ...base, team: "Empty", home: empty },
    { ...base, team: "OneFive", home: { ...base.home, goals_for_per_match: 1.5 } },
    { ...base, team: "OneFiveFour", home: { ...base.home, goals_for_per_match: 1.54 } },
  ];

  it("keeps missing values last in both directions and shows them as –", () => {
    render(<Harness teams={teams} initial={[{ id: "home.goals_for_per_match", desc: true }]} />);
    expect(teamOrder()).toEqual(["OneFiveFour", "OneFive", "Empty"]);
    expect(within(rowFor("Empty")).getAllByRole("cell")[9]?.textContent).toBe("–");
    fireEvent.click(screen.getByRole("button", { name: "Sort by Goals for per match (home)" }));
    expect(teamOrder()).toEqual(["OneFive", "OneFiveFour", "Empty"]);
  });

  it("sorts on full precision: 1.54 above 1.5 though both show 1.5", () => {
    render(<Harness teams={teams} initial={[{ id: "home.goals_for_per_match", desc: true }]} />);
    expect(within(rowFor("OneFiveFour")).getAllByRole("cell")[9]?.textContent).toBe("1.5");
    expect(within(rowFor("OneFive")).getAllByRole("cell")[9]?.textContent).toBe("1.5");
    expect(teamOrder().slice(0, 2)).toEqual(["OneFiveFour", "OneFive"]);
  });

  it("puts a missing run last both ways", () => {
    render(<Harness teams={teams} initial={[{ id: "home.current_run", desc: true }]} />);
    expect(teamOrder().at(-1)).toBe("Empty");
    fireEvent.click(screen.getByRole("button", { name: "Sort by Current Run (home)" }));
    expect(teamOrder().at(-1)).toBe("Empty");
  });
});
