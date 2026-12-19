import { describe, expect, it } from "vitest";
import { goldenFixtures, goldenLeague } from "../test-utils.ts";
import type { Fixture, FixtureWindow } from "../types/generated.ts";
import {
  competitionFor,
  type FixtureRow,
  groupByLocalDate,
  HIDE_AFTER_MS,
  joinFixtures,
  kickoffTime,
  sideCells,
  visibleFixtures,
  windowLabel,
} from "./fixtures.ts";

const E0 = goldenLeague("E0");
const FILE = goldenFixtures();
const E0_FIXTURES = competitionFor(FILE, "E0")?.fixtures ?? [];

function fixture(kickoff: string, home = "arsenal", away = "chelsea"): Fixture {
  return {
    kickoff,
    status: "scheduled",
    time_confirmed: true,
    matchday: 17,
    home: { league: "E0", slug: home, name: home },
    away: { league: "E0", slug: away, name: away },
  };
}

function rows(...fixtures: Fixture[]): FixtureRow[] {
  return joinFixtures(fixtures, E0);
}

describe("competitionFor", () => {
  it("finds a league's fixtures and lists every league, even with none", () => {
    expect(FILE.competitions.map((c) => c.code)).toEqual(["E0", "SP1", "I1", "D1"]);
    expect(E0_FIXTURES).toHaveLength(4);
    expect(competitionFor(FILE, "I1")?.fixtures).toEqual([]);
    expect(competitionFor(FILE, "XX")).toBeUndefined();
  });
});

describe("joinFixtures", () => {
  it("joins both teams by slug", () => {
    const [first] = joinFixtures(E0_FIXTURES, E0);
    expect(first?.home?.team).toBe("Man City");
    expect(first?.away?.team).toBe("Man United");
  });

  it("gives null for a team the league file doesn't have, or from another league", () => {
    const other: Fixture = {
      ...fixture("2026-12-19T15:00:00Z", "arsenal", "nobody-fc"),
      home: { league: "SP1", slug: "arsenal", name: "Arsenal" },
    };
    const [row] = joinFixtures([other], E0);
    expect(row?.home).toBeNull();
    expect(row?.away).toBeNull();
  });
});

describe("visibleFixtures", () => {
  const now = new Date("2026-12-19T15:00:00Z");

  it("keeps a kick-off exactly three hours ago and hides one a second older", () => {
    const exactly = new Date(now.getTime() - HIDE_AFTER_MS).toISOString();
    const older = new Date(now.getTime() - HIDE_AFTER_MS - 1000).toISOString();
    const kept = visibleFixtures(rows(fixture(older, "fulham"), fixture(exactly)), now);
    expect(kept.map((r) => r.fixture.home.slug)).toEqual(["arsenal"]);
  });

  it("keeps future and in-progress fixtures, earliest first, ties by slug", () => {
    const kept = visibleFixtures(
      rows(
        fixture("2026-12-20T14:00:00Z", "everton"),
        fixture("2026-12-19T17:30:00Z", "liverpool"),
        fixture("2026-12-19T17:30:00Z", "brighton"),
        fixture("2026-12-19T14:00:00Z", "fulham"), // started an hour ago
      ),
      now,
    );
    expect(kept.map((r) => r.fixture.home.slug)).toEqual([
      "fulham",
      "brighton",
      "liverpool",
      "everton",
    ]);
  });

  it("hides everything once the window is long past", () => {
    expect(visibleFixtures(joinFixtures(E0_FIXTURES, E0), new Date("2026-12-23"))).toEqual([]);
  });
});

describe("groupByLocalDate", () => {
  // 23:30 and 03:00 UTC straddle midnight in London only.
  const late = rows(fixture("2026-12-19T23:30:00Z", "fulham"), fixture("2026-12-20T03:00:00Z"));

  it.each([
    ["Europe/London", ["Saturday 19 December", "Sunday 20 December"], [1, 1]],
    ["America/New_York", ["Saturday 19 December"], [2]],
    ["Asia/Tokyo", ["Sunday 20 December"], [2]],
  ])("in %s", (zone, headings, sizes) => {
    const groups = groupByLocalDate(late, zone);
    expect(groups.map((g) => g.heading)).toEqual(headings);
    expect(groups.map((g) => g.rows.length)).toEqual(sizes);
  });

  it("keys groups by the local date", () => {
    expect(groupByLocalDate(late, "Europe/London").map((g) => g.key)).toEqual([
      "2026-12-19",
      "2026-12-20",
    ]);
  });
});

describe("kickoffTime", () => {
  it.each([
    ["Europe/London", "12:30"],
    ["Europe/Athens", "14:30"],
    ["America/New_York", "07:30"],
  ])("in %s", (zone, time) => {
    expect(kickoffTime("2026-12-19T12:30:00Z", zone)).toBe(time);
  });

  it("follows summer time", () => {
    expect(kickoffTime("2027-06-12T14:00:00Z", "Europe/London")).toBe("15:00");
  });
});

describe("windowLabel", () => {
  it.each<[FixtureWindow, string]>([
    [FILE.window, "weekend (Fri–Mon), Fri 18 – Mon 21 December"],
    [
      {
        kind: "midweek",
        start: "2026-12-22T00:00:00Z",
        end: "2026-12-25T00:00:00Z",
      },
      "midweek (Tue–Thu), Tue 22 – Thu 24 December",
    ],
    // Summer: London midnights are 23:00Z.
    [
      {
        kind: "weekend",
        start: "2027-06-10T23:00:00Z",
        end: "2027-06-14T23:00:00Z",
      },
      "weekend (Fri–Mon), Fri 11 – Mon 14 June",
    ],
    // Across a month end.
    [
      {
        kind: "weekend",
        start: "2027-01-29T00:00:00Z",
        end: "2027-02-02T00:00:00Z",
      },
      "weekend (Fri–Mon), Fri 29 January – Mon 1 February",
    ],
  ])("%j", (window, label) => {
    expect(windowLabel(window)).toBe(label);
  });
});

describe("sideCells (the mirror)", () => {
  const [row] = joinFixtures(E0_FIXTURES, E0);
  const home = sideCells(row?.home ?? null, "home");
  const away = sideCells(row?.away ?? null, "away");

  it("lays the home side out left to right towards the centre", () => {
    expect(home.map((c) => c.id)).toEqual([
      "pos",
      "matches",
      "all.for",
      "all.against",
      "all.run",
      "all.last5",
      "home.for",
      "home.against",
      "home.run",
      "home.last5",
    ]);
  });

  it("lays the away side out as the exact mirror", () => {
    expect(away.map((c) => c.id)).toEqual([
      "away.last5",
      "away.run",
      "away.against",
      "away.for",
      "all.last5",
      "all.run",
      "all.against",
      "all.for",
      "matches",
      "pos",
    ]);
    const shape = (id: string) => id.replace(/^(home|away)\./, "venue.");
    expect(away.map((c) => shape(c.id))).toEqual(home.map((c) => shape(c.id)).reverse());
  });

  it("puts the newest result nearest the centre on both sides", () => {
    const last5 = (cells: typeof home, id: string) => {
      const cell = cells.find((c) => c.id === id);
      return cell?.kind === "last5" ? cell : undefined;
    };
    // Stored newest first: Man City home NG GG NG GG GG, Man United away GG NG NG GG GG.
    expect(row?.home?.home.last5).toEqual(["NG", "GG", "NG", "GG", "GG"]);
    expect(last5(home, "home.last5")).toMatchObject({
      outcomes: ["GG", "GG", "NG", "GG", "NG"],
      order: "oldest-first",
    });
    expect(row?.away?.away.last5).toEqual(["GG", "NG", "NG", "GG", "GG"]);
    expect(last5(away, "away.last5")).toMatchObject({
      outcomes: ["GG", "NG", "NG", "GG", "GG"],
      order: "newest-first",
    });
    // The chip nearest the centre is the newest on each side.
    expect(last5(home, "home.last5")?.outcomes.at(-1)).toBe(row?.home?.home.last5[0]);
    expect(last5(away, "away.last5")?.outcomes[0]).toBe(row?.away?.away.last5[0]);
    // The data itself is not reordered.
    expect(row?.home?.home.last5).toEqual(["NG", "GG", "NG", "GG", "GG"]);
  });

  it("reads overall stats for both sides and the venue's for the inner block", () => {
    const value = (cells: typeof home, id: string) => {
      const cell = cells.find((c) => c.id === id);
      return cell && "value" in cell ? cell.value : undefined;
    };
    expect(value(home, "matches")).toBe(row?.home?.all.matches);
    expect(value(home, "all.for")).toBe(row?.home?.all.goals_for_per_match);
    expect(value(home, "home.for")).toBe(row?.home?.home.goals_for_per_match);
    expect(value(away, "away.against")).toBe(row?.away?.away.goals_against_per_match);
  });

  it("gives empty cells for a missing team", () => {
    const cells = sideCells(null, "away");
    for (const cell of cells) {
      if ("value" in cell) expect(cell.value).toBeNull();
      if (cell.kind === "run") expect(cell.run).toBeNull();
      if (cell.kind === "last5") expect(cell).toMatchObject({ outcomes: [], missing: true });
    }
  });
});
