/**
 * Pure helpers for the Fixtures page (ADR-0015): join fixtures.json with the league
 * file by slug, hide fixtures that are well under way, group them by the visitor's local
 * date, and lay out each side's cells as a true mirror around the centre.
 *
 * Clock and time zone are parameters, so tests are deterministic; the page passes the
 * real clock and the visitor's zone (undefined).
 */
import type {
  Fixture,
  FixtureCompetition,
  FixturesFile,
  FixtureWindow,
  LeagueFile,
  Outcome,
  Run,
  TeamStats,
} from "../types/generated.ts";

/** A fixture joined with both teams' season figures; null when a team isn't in the file. */
export type FixtureRow = {
  fixture: Fixture;
  home: TeamStats | null;
  away: TeamStats | null;
};

/** Fixtures whose kick-off was more than this long ago are hidden. */
export const HIDE_AFTER_MS = 3 * 60 * 60 * 1000;

/** The time zone fixtures.json takes its windows in. */
const WINDOW_TIME_ZONE = "Europe/London";

/** One league's entry in fixtures.json, or undefined if it isn't listed. */
export function competitionFor(file: FixturesFile, code: string): FixtureCompetition | undefined {
  return file.competitions.find((c) => c.code === code);
}

/**
 * Each fixture with its teams' stats from the league file, matched by slug. A team from
 * another league, or one the league file doesn't have, is null: the page shows "–".
 */
export function joinFixtures(fixtures: Fixture[], league: LeagueFile): FixtureRow[] {
  const bySlug = new Map<string, TeamStats>();
  for (const team of league.teams) if (team.slug) bySlug.set(team.slug, team);
  const find = (side: Fixture["home"]): TeamStats | null =>
    side.league === league.league.code ? (bySlug.get(side.slug) ?? null) : null;
  return fixtures.map((fixture) => ({
    fixture,
    home: find(fixture.home),
    away: find(fixture.away),
  }));
}

function kickoffMs(row: FixtureRow): number {
  return Date.parse(row.fixture.kickoff);
}

/**
 * The fixtures still worth showing at `now`: kick-off at most three hours ago (so a
 * match in progress stays listed), earliest first. Ties go by home, then away slug,
 * the order fixtures.json uses.
 */
export function visibleFixtures(rows: FixtureRow[], now: Date): FixtureRow[] {
  const cutoff = now.getTime() - HIDE_AFTER_MS;
  return rows
    .filter((row) => kickoffMs(row) >= cutoff)
    .sort(
      (a, b) =>
        kickoffMs(a) - kickoffMs(b) ||
        a.fixture.home.slug.localeCompare(b.fixture.home.slug) ||
        a.fixture.away.slug.localeCompare(b.fixture.away.slug),
    );
}

export type DateGroup = {
  /** "2026-12-19" in the display time zone: a stable React key. */
  key: string;
  /** "Saturday 19 December". */
  heading: string;
  rows: FixtureRow[];
};

/** Rows grouped under their local date, in order. `timeZone` undefined: the visitor's. */
export function groupByLocalDate(rows: FixtureRow[], timeZone?: string): DateGroup[] {
  const keyFormat = new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    timeZone,
  });
  const headingFormat = new Intl.DateTimeFormat("en-GB", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone,
  });
  const groups: DateGroup[] = [];
  for (const row of rows) {
    const date = new Date(row.fixture.kickoff);
    const key = keyFormat.format(date);
    const last = groups.at(-1);
    if (last?.key === key) last.rows.push(row);
    else groups.push({ key, heading: headingFormat.format(date), rows: [row] });
  }
  return groups;
}

/** A kick-off as "15:00" (24-hour) in the display time zone. */
export function kickoffTime(iso: string, timeZone?: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone,
  }).format(new Date(iso));
}

/** The visitor's time zone name, e.g. "Europe/Athens", for the "your time zone" note. */
export function localTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone;
}

const WINDOW_KIND: Record<FixtureWindow["kind"], string> = {
  weekend: "weekend (Fri–Mon)",
  midweek: "midweek (Tue–Thu)",
};

/**
 * "weekend (Fri–Mon), Fri 18 – Mon 21 December". Days are taken in London time, as the
 * window is defined; the end is excluded, so the last day shown is the one before it.
 */
export function windowLabel(window: FixtureWindow): string {
  const start = new Date(window.start);
  const last = new Date(Date.parse(window.end) - 1);
  const part = (date: Date, withMonth: boolean) =>
    new Intl.DateTimeFormat("en-GB", {
      weekday: "short",
      day: "numeric",
      ...(withMonth ? { month: "long" } : {}),
      timeZone: WINDOW_TIME_ZONE,
    }).format(date);
  const month = (date: Date) =>
    new Intl.DateTimeFormat("en-GB", { month: "long", timeZone: WINDOW_TIME_ZONE }).format(date);
  const sameMonth = month(start) === month(last);
  return `${WINDOW_KIND[window.kind]}, ${part(start, !sameMonth)} – ${part(last, true)}`;
}

// --- The mirrored row --------------------------------------------------------------------

export type Side = "home" | "away";
/** Which of the team's records a cell reads: the whole season or this venue. */
export type Scope = "all" | Side;
export type Last5Order = "oldest-first" | "newest-first";

/** One stat cell of one side. `id` is unique within a side and names its header. */
export type SideCell =
  | { id: "pos"; kind: "pos" }
  | { id: "matches"; kind: "matches"; value: number | null }
  | { id: `${Scope}.for`; kind: "for"; scope: Scope; value: number | null }
  | { id: `${Scope}.against`; kind: "against"; scope: Scope; value: number | null }
  | { id: `${Scope}.run`; kind: "run"; scope: Scope; run: Run | null }
  | {
      id: `${Scope}.last5`;
      kind: "last5";
      scope: Scope;
      /** In display order: see `order`. Empty when the team is missing. */
      outcomes: Outcome[];
      order: Last5Order;
      missing: boolean;
    };

function scopeCells(team: TeamStats | null, scope: Scope, order: Last5Order): SideCell[] {
  const stats = team?.[scope] ?? null;
  const stored = stats?.last5 ?? []; // newest first in the data
  return [
    { id: `${scope}.for`, kind: "for", scope, value: stats?.goals_for_per_match ?? null },
    {
      id: `${scope}.against`,
      kind: "against",
      scope,
      value: stats?.goals_against_per_match ?? null,
    },
    { id: `${scope}.run`, kind: "run", scope, run: stats?.current_run ?? null },
    {
      id: `${scope}.last5`,
      kind: "last5",
      scope,
      outcomes: order === "oldest-first" ? [...stored].reverse() : stored,
      order,
      missing: stats === null,
    },
  ];
}

/**
 * One side's cells in display order, mirrored around the centre:
 *
 *   home: Pos | M | Overall For Against Run Last5 | Home For Against Run Last5 | centre
 *   away: centre | Away Last5 Run Against For | Overall Last5 Run Against For | M | Pos
 *
 * Last 5 reads oldest to newest on the left and newest to oldest on the right, so the
 * newest result is always the chip nearest the centre. `team` null gives empty cells.
 */
export function sideCells(team: TeamStats | null, side: Side): SideCell[] {
  const order: Last5Order = side === "home" ? "oldest-first" : "newest-first";
  const cells: SideCell[] = [
    { id: "pos", kind: "pos" },
    { id: "matches", kind: "matches", value: team?.all.matches ?? null },
    ...scopeCells(team, "all", order),
    ...scopeCells(team, side, order),
  ];
  return side === "home" ? cells : cells.reverse();
}
