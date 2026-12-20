import type { SortingState } from "@tanstack/react-table";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { goldenLeague } from "../../test-utils.ts";
import type { TeamStats, VenueStats } from "../../types/generated.ts";
import { DEFAULT_SORTING } from "./sorting.ts";
import { TeamTable } from "./TeamTable.tsx";
import type { TableView } from "./view.ts";

const E0 = goldenLeague("E0");

function Harness({
  teams,
  initial = DEFAULT_SORTING,
  view = "all",
}: {
  teams: TeamStats[];
  initial?: SortingState;
  view?: TableView;
}) {
  const [sorting, setSorting] = useState(initial);
  return (
    <TeamTable
      leagueName="Premier League"
      teams={teams}
      view={view}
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

/** What each data cell should show for one venue's block of 11 cells. */
function expectedVenue(v: VenueStats): string[] {
  const one = (x: number | null) => (x === null ? "–" : x.toFixed(1));
  const pct = (x: number | null) => (x === null ? "–" : String(Math.round(x)));
  const run = v.current_run ? `${v.current_run.kind} ${v.current_run.length}` : "–";
  return [
    String(v.matches),
    String(v.wins),
    String(v.draws),
    String(v.losses),
    one(v.goals_for_per_match),
    one(v.goals_against_per_match),
    pct(v.gg_pct),
    run,
    `last5:${v.last5.join(",")}`,
    String(v.no_score_streak),
    String(v.no_concede_streak),
  ];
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
      String(team.all.points),
      ...expectedVenue(team.all),
      ...expectedVenue(team.home),
      ...expectedVenue(team.away),
      last
        ? `${last.venue === "home" ? "vs" : "@"} ${last.opponent} ${last.goals_for}–${last.goals_against}`
        : "–",
    ];
    expect(cells).toEqual(expected);
  });

  it("pins Arsenal and Brighton's key figures as literals", () => {
    render(<Harness teams={E0.teams} />);
    const arsenal = within(rowFor("Arsenal")).getAllByRole("cell").map(cellText);
    expect(arsenal[0]).toBe("30"); // P
    expect(arsenal[1]).toBe("13"); // M
    expect(arsenal.slice(5, 10)).toEqual(["1.5", "0.8", "38", "GG 3", "last5:GG,GG,GG,NG,NG"]);
    expect(arsenal.at(-1)).toBe("@ Brentford 1–1");

    const brighton = within(rowFor("Brighton")).getAllByRole("cell");
    expect(brighton.slice(5, 9).map(cellText)).toEqual(["2.0", "0.8", "15", "NG 10"]);
    // In A Row Without Scoring / conceding: 3 and 1, both highlighted.
    expect(brighton.slice(10, 12).map(cellText)).toEqual(["3", "1"]);
    for (const cell of brighton.slice(10, 12)) {
      expect(cell.querySelector("[data-highlight]")).not.toBeNull();
    }
    // Arsenal's 0s are not highlighted.
    const arsenalStreaks = within(rowFor("Arsenal")).getAllByRole("cell").slice(10, 12);
    for (const cell of arsenalStreaks) expect(cell.querySelector("[data-highlight]")).toBeNull();
  });

  it("has grouped, scoped headers in the brief's order", () => {
    render(<Harness teams={E0.teams} />);
    const groups = screen
      .getAllByRole("columnheader")
      .filter((th) => th.getAttribute("scope") === "colgroup");
    expect(groups.map((th) => [th.textContent, th.getAttribute("colspan")])).toEqual([
      ["Overall", "11"],
      ["Home", "11"],
      ["Away", "11"],
      ["Last Match", "1"],
      ...[1, 2, 3].flatMap(() => [
        ["Results", "4"],
        ["Goals", "7"],
      ]),
    ]);
    // Every group's streak columns use the same short labels.
    const streaks = screen
      .getAllByRole("columnheader")
      .filter((th) => /^without (Scoring|Conceding)/.test(th.textContent ?? ""));
    expect(streaks).toHaveLength(6);
    // Team and P span all three header rows, outside the groups.
    for (const name of ["Sort by Team", "Sort by P: Points"]) {
      const th = screen.getByRole("button", { name }).closest("th");
      expect(th?.getAttribute("scope")).toBe("col");
      expect(th?.getAttribute("rowspan")).toBe("3");
      expect(th?.hasAttribute("headers")).toBe(false);
    }
    expect(screen.getAllByRole("rowheader")).toHaveLength(E0.teams.length);
    expect(screen.getByRole("region", { name: "Premier League team table" }).tabIndex).toBe(0);
  });

  it("links every cell to its team, group, sub-group and column headers", () => {
    render(<Harness teams={E0.teams} />);
    const named = (el: Element | undefined) =>
      (el?.getAttribute("headers") ?? "").split(" ").map((id) => {
        const th = document.getElementById(id);
        if (th?.tagName !== "TH") throw new Error(`no header cell with id ${id}`);
        return th.querySelector("button")?.getAttribute("aria-label") ?? th.textContent;
      });
    const cells = within(rowFor("Arsenal")).getAllByRole("cell");
    expect(named(cells[0])).toEqual(["Arsenal", "Sort by P: Points"]);
    expect(named(cells[2])).toEqual(["Arsenal", "Overall", "Results", "Sort by W: Wins (all)"]);
    expect(named(cells[19])).toEqual(["Arsenal", "Home", "Goals", "Sort by Current Run (home)"]);
    for (const cell of cells) expect(named(cell).length).toBeGreaterThan(1);
    const wins = screen.getByRole("button", { name: "Sort by W: Wins (away)" }).closest("th");
    expect(named(wins ?? undefined)).toEqual(["Away", "Results"]);
    const ids = Array.from(document.querySelectorAll("[id]"), (el) => el.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("spells out P, M, W, D and L in an abbr tooltip", () => {
    render(<Harness teams={E0.teams} />);
    const abbrs = Array.from(document.querySelectorAll("thead abbr"), (el) => [
      el.textContent,
      el.getAttribute("title"),
    ]);
    const results = [
      ["M", "Matches"],
      ["W", "Wins"],
      ["D", "Draws"],
      ["L", "Losses"],
    ];
    expect(abbrs).toEqual([["P", "Points"], ...results, ...results, ...results]);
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
    expect(cells[0]?.className).toContain("tabular-nums"); // P
  });

  it("draws a line between every column and under every header row", () => {
    render(<Harness teams={E0.teams} />);
    const [first, ...rest] = within(rowFor("Arsenal")).getAllByRole("cell");
    // The first cell sits against the sticky team column's own edge.
    expect(first?.className).not.toMatch(/border-l/);
    for (const td of rest) expect(td.className).toMatch(/border-l/);
    const thead = screen.getByRole("table").querySelector("thead");
    const headerRows = Array.from(thead?.querySelectorAll("tr") ?? []);
    expect(headerRows).toHaveLength(3);
    for (const tr of headerRows) expect(tr.className).toContain("border-b-slate-300");
    // Group starts keep the stronger line.
    expect(screen.getByRole("columnheader", { name: "Home" }).className).toContain("border-l-2");
  });

  it("keeps the team column sticky, and the group and sub-group lines in place", () => {
    render(<Harness teams={E0.teams} />);
    const team = screen.getByRole("rowheader", { name: "Arsenal" });
    expect(team.className).toMatch(/\bsticky\b/);
    expect(team.className).toMatch(/\bleft-0\b/);
    const cells = within(rowFor("Arsenal")).getAllByRole("cell");
    const indexesWith = (pattern: RegExp) =>
      cells.flatMap((td, i) => (pattern.test(td.className) ? [i] : []));
    // Strong lines start Overall, Home, Away and Last Match; medium ones start each Goals.
    expect(indexesWith(/border-l-2/)).toEqual([1, 12, 23, 34]);
    expect(indexesWith(/border-l border-l-slate-400/)).toEqual([5, 16, 27]);
    expect(indexesWith(/border-dashed/)).toEqual([]);
    for (const th of screen.getAllByRole("columnheader", { name: "Goals" })) {
      expect(th.className).toContain("border-l border-l-slate-400");
    }
  });

  it("names every sort button with its visible header text (WCAG 2.5.3, label in name)", () => {
    render(<Harness teams={E0.teams} />);
    const buttons = screen.getAllByRole("button", { name: /^Sort by / });
    expect(buttons.length).toBeGreaterThan(20);
    for (const button of buttons) {
      const visible = button.textContent?.replace(/[▲▼]/g, "").trim().toLowerCase() ?? "";
      expect(visible).not.toBe("");
      const words =
        button
          .getAttribute("aria-label")
          ?.toLowerCase()
          .split(/[\s:]+/) ?? [];
      // As whole words, as axe checks it: "p" must not pass because of "points".
      for (const word of visible.split(/\s+/)) expect(words).toContain(word);
    }
  });

  it("marks sortable headers with aria-sort and sorts with their buttons", () => {
    render(<Harness teams={E0.teams} />);
    const button = screen.getByRole("button", { name: "Sort by GG % (all)" });
    const th = button.closest("th");
    expect(th?.getAttribute("aria-sort")).toBe("none");
    expect(
      screen.getByRole("button", { name: "Sort by Team" }).closest("th")?.getAttribute("aria-sort"),
    ).toBe("none");
    expect(
      screen
        .getByRole("button", { name: "Sort by P: Points" })
        .closest("th")
        ?.getAttribute("aria-sort"),
    ).toBe("descending");

    fireEvent.click(button); // first click: high to low
    expect(th?.getAttribute("aria-sort")).toBe("descending");
    const desc = E0.teams.map((t) => t.all.gg_pct ?? -1).sort((a, b) => b - a);
    expect(columnTexts(7)).toEqual(desc.map((x) => String(Math.round(x))));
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
    const desc = columnTexts(8);
    expect(desc[0]).toBe("GG 5");
    expect(desc.at(-1)).toBe("NG 10");
    expect(desc.map(keyOf)).toEqual([...desc.map(keyOf)].sort((a, b) => b - a));

    fireEvent.click(screen.getByRole("button", { name: "Sort by Current Run (all)" }));
    const asc = columnTexts(8);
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
    wins: 0,
    draws: 0,
    losses: 0,
    points: 0,
    goal_difference: 0,
  };
  const teams: TeamStats[] = [
    { ...base, team: "Empty", home: empty },
    { ...base, team: "OneFive", home: { ...base.home, goals_for_per_match: 1.5 } },
    { ...base, team: "OneFiveFour", home: { ...base.home, goals_for_per_match: 1.54 } },
  ];

  it("keeps missing values last in both directions and shows them as –", () => {
    render(<Harness teams={teams} initial={[{ id: "home.goals_for_per_match", desc: true }]} />);
    expect(teamOrder()).toEqual(["OneFiveFour", "OneFive", "Empty"]);
    expect(within(rowFor("Empty")).getAllByRole("cell")[16]?.textContent).toBe("–");
    fireEvent.click(screen.getByRole("button", { name: "Sort by Goals for per match (home)" }));
    expect(teamOrder()).toEqual(["OneFive", "OneFiveFour", "Empty"]);
  });

  it("sorts on full precision: 1.54 above 1.5 though both show 1.5", () => {
    render(<Harness teams={teams} initial={[{ id: "home.goals_for_per_match", desc: true }]} />);
    expect(within(rowFor("OneFiveFour")).getAllByRole("cell")[16]?.textContent).toBe("1.5");
    expect(within(rowFor("OneFive")).getAllByRole("cell")[16]?.textContent).toBe("1.5");
    expect(teamOrder().slice(0, 2)).toEqual(["OneFiveFour", "OneFive"]);
  });

  it("puts a missing run last both ways", () => {
    render(<Harness teams={teams} initial={[{ id: "home.current_run", desc: true }]} />);
    expect(teamOrder().at(-1)).toBe("Empty");
    fireEvent.click(screen.getByRole("button", { name: "Sort by Current Run (home)" }));
    expect(teamOrder().at(-1)).toBe("Empty");
  });
});

describe("TeamTable default sort: the league table", () => {
  it("orders the golden Premier League by points", () => {
    render(<Harness teams={E0.teams} />);
    expect(teamOrder().slice(0, 5)).toEqual([
      "Arsenal",
      "Man City",
      "Liverpool",
      "Brighton",
      "Bournemouth",
    ]);
    expect(screen.getByRole("table").querySelector("caption")?.textContent).toBe(
      "Premier League teams, sorted by Points, high to low",
    );
  });

  const base = E0.teams[0] as TeamStats;
  const make = (team: string, points: number, goal_difference: number, goals_for: number) => ({
    ...base,
    team,
    all: { ...base.all, points, goal_difference, goals_for },
  });

  it("breaks ties by goal difference, goals for, then name A→Z", () => {
    // In file order (by name), as the data is.
    const teams = [
      make("Alpha", 10, 2, 9),
      make("Bravo", 10, 5, 9),
      make("Charlie", 10, 5, 12),
      make("Delta", 12, -3, 4),
      make("Echo", 10, 2, 9),
    ];
    render(<Harness teams={teams} />);
    expect(teamOrder()).toEqual(["Delta", "Charlie", "Bravo", "Alpha", "Echo"]);
    fireEvent.click(screen.getByRole("button", { name: "Sort by P: Points" }));
    expect(teamOrder()).toEqual(["Echo", "Alpha", "Bravo", "Charlie", "Delta"]);
  });

  it("shows – and keeps A→Z when the data has no points yet", () => {
    const older = E0.teams.map((t) => {
      const { wins, draws, losses, points, goal_difference, ...all } = t.all;
      return { ...t, all };
    });
    render(<Harness teams={older} />);
    expect(teamOrder()).toEqual(older.map((t) => t.team));
    const cells = within(rowFor("Arsenal")).getAllByRole("cell").map(cellText);
    expect(cells.slice(0, 5)).toEqual(["–", "13", "–", "–", "–"]);
  });
});

describe("TeamTable views", () => {
  it.each([
    ["overall", "Overall", "all"],
    ["home", "Home", "home"],
    ["away", "Away", "away"],
  ] as const)("shows only one group for %s, with Team, P and Last Match", (view, header, venue) => {
    render(<Harness teams={E0.teams} view={view} />);
    const groups = screen
      .getAllByRole("columnheader")
      .filter((th) => th.getAttribute("scope") === "colgroup");
    expect(groups.map((th) => th.textContent)).toEqual([header, "Last Match", "Results", "Goals"]);
    const arsenal = E0.teams.find((t) => t.team === "Arsenal") as TeamStats;
    const cells = within(rowFor("Arsenal")).getAllByRole("cell").map(cellText);
    expect(cells).toEqual(["30", ...expectedVenue(arsenal[venue]), "@ Brentford 1–1"]);
  });

  it("keeps a sort on a hidden column, and the caption says so", () => {
    const initial = [{ id: "home.wins", desc: true }];
    const { unmount } = render(<Harness teams={E0.teams} initial={initial} />);
    const all = teamOrder();
    unmount();
    render(<Harness teams={E0.teams} initial={initial} view="away" />);
    expect(teamOrder()).toEqual(all);
    expect(screen.getByRole("table").querySelector("caption")?.textContent).toContain(
      "sorted by Wins (home), high to low",
    );
  });
});
