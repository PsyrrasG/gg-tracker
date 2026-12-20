/**
 * The team table's columns, in the brief's order:
 * Team | P | Overall | Home | Away | Last Match. Overall, Home and Away each split into
 * Results (M, W, D, L) and Goals (For, Against, GG %, run, last 5, then without scoring
 * and without conceding). Accessors return full-precision numbers (or
 * undefined when missing); cells format for display.
 */
import {
  columnVisibilityFeature,
  createColumnHelper,
  createSortedRowModel,
  rowSortingFeature,
  tableFeatures,
} from "@tanstack/react-table";
import type { Last5Order } from "../../data/fixtures.ts";
import { MISSING, opponentLabel, perMatch, runKey, scoreLabel, wholePct } from "../../format.ts";
import type { TeamStats, VenueStats } from "../../types/generated.ts";
import { Last5Chips, RunPill, StreakValue } from "./cells.tsx";
import {
  compareNumbers,
  comparePoints,
  compareText,
  DEFAULT_SORT_ID,
  orUndefined,
} from "./sorting.ts";
import { TeamName } from "./TeamName.tsx";
import type { TableView } from "./view.ts";

export type ColumnMeta = {
  /** Thick left border: the first column of a group. */
  groupStart?: boolean;
  /** Medium left border: the Goals sub-group starts here. */
  subgroupStart?: boolean;
  /** No light column line on the left: the team column, and what sits beside its edge. */
  noLine?: boolean;
  /** A number column: tabular figures, so digits line up. */
  numeric?: boolean;
  /** Full name for the caption and the sort button's label, e.g. "GG % (home)". */
  label: string;
  /** A Last 5 column: the header shows this order's direction under its label. */
  last5Order?: Last5Order;
  /** A small word shown above the header, e.g. "without" over "Scoring". */
  over?: string;
  /** What a one-letter header stands for, shown as its <abbr> tooltip: "Wins" for W. */
  abbr?: string;
};

export const features = tableFeatures({
  columnVisibilityFeature,
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  columnMeta: {} as ColumnMeta,
});

const helper = createColumnHelper<typeof features, TeamStats>();

type Venue = "all" | "home" | "away";
const VENUE_NAME: Record<Venue, string> = { all: "all", home: "home", away: "away" };

const numberSort = {
  sortFn: (
    a: { getValue: (id: string) => unknown },
    b: { getValue: (id: string) => unknown },
    id: string,
  ) => compareNumbers(a.getValue(id) as number, b.getValue(id) as number),
  sortUndefined: "last" as const,
  sortDescFirst: true,
};

function stat(venue: Venue, key: keyof VenueStats, header: string, label: string) {
  return { id: `${venue}.${key}`, header, label };
}

const RESULTS = [
  { key: "matches", header: "M", abbr: "Matches" },
  { key: "wins", header: "W", abbr: "Wins" },
  { key: "draws", header: "D", abbr: "Draws" },
  { key: "losses", header: "L", abbr: "Losses" },
] as const;

/** M, W, D, L for one venue. */
function resultColumns(venue: Venue) {
  return helper.columns(
    RESULTS.map(({ key, header, abbr }, i) =>
      helper.accessor((t) => orUndefined(t[venue][key]), {
        id: `${venue}.${key}`,
        header,
        meta: {
          label: `${abbr} (${VENUE_NAME[venue]})`,
          abbr,
          numeric: true,
          ...(i === 0 ? { groupStart: true } : {}),
        },
        cell: (ctx) => ctx.row.original[venue][key] ?? MISSING,
        ...numberSort,
      }),
    ),
  );
}

/** For, Against, GG %, Current Run, Last 5 for one venue. */
function goalColumns(venue: Venue) {
  const pick = (t: TeamStats) => t[venue];
  const name = VENUE_NAME[venue];
  const gf = stat(venue, "goals_for_per_match", "For", `Goals for per match (${name})`);
  const ga = stat(venue, "goals_against_per_match", "Against", `Goals against per match (${name})`);
  const gg = stat(venue, "gg_pct", "GG %", `GG % (${name})`);
  const run = stat(venue, "current_run", "Current Run", `Current Run (${name})`);
  const last5 = stat(venue, "last5", "Last 5", `Last 5 (${name})`);
  return helper.columns([
    helper.accessor((t) => orUndefined(pick(t).goals_for_per_match), {
      id: gf.id,
      header: gf.header,
      meta: { label: gf.label, numeric: true, subgroupStart: true },
      cell: (ctx) => perMatch(pick(ctx.row.original).goals_for_per_match),
      ...numberSort,
    }),
    helper.accessor((t) => orUndefined(pick(t).goals_against_per_match), {
      id: ga.id,
      header: ga.header,
      meta: { label: ga.label, numeric: true },
      cell: (ctx) => perMatch(pick(ctx.row.original).goals_against_per_match),
      ...numberSort,
    }),
    helper.accessor((t) => orUndefined(pick(t).gg_pct), {
      id: gg.id,
      header: gg.header,
      meta: { label: gg.label, numeric: true },
      cell: (ctx) => wholePct(pick(ctx.row.original).gg_pct),
      ...numberSort,
    }),
    helper.accessor((t) => orUndefined(runKey(pick(t).current_run)), {
      id: run.id,
      header: run.header,
      meta: { label: run.label },
      cell: (ctx) => <RunPill run={pick(ctx.row.original).current_run} />,
      ...numberSort,
    }),
    helper.display({
      id: last5.id,
      header: last5.header,
      // The data's order, newest first: the header says "New ← Old".
      meta: { label: last5.label, last5Order: "newest-first" },
      cell: (ctx) => <Last5Chips outcomes={pick(ctx.row.original).last5} order="newest-first" />,
      enableSorting: false,
    }),
  ]);
}

/** "without Scoring" and "without Conceding" counts for one venue. */
function streakColumns(venue: Venue) {
  const pick = (t: TeamStats) => t[venue];
  const name = VENUE_NAME[venue];
  return helper.columns([
    helper.accessor((t) => pick(t).no_score_streak, {
      id: `${venue}.no_score_streak`,
      header: "Scoring",
      meta: {
        // The accessible name must contain the visible header (WCAG 2.5.3).
        over: "without",
        label: `without Scoring: matches in a row without scoring (${name})`,
        numeric: true,
      },
      cell: (ctx) => <StreakValue value={pick(ctx.row.original).no_score_streak} />,
      ...numberSort,
    }),
    helper.accessor((t) => pick(t).no_concede_streak, {
      id: `${venue}.no_concede_streak`,
      header: "Conceding",
      meta: {
        over: "without",
        label: `without Conceding: matches in a row without conceding (${name})`,
        numeric: true,
      },
      cell: (ctx) => <StreakValue value={pick(ctx.row.original).no_concede_streak} />,
      ...numberSort,
    }),
  ]);
}

/** One venue's group: its Results and Goals sub-groups. */
function venueGroup(venue: Venue, header: string) {
  return helper.group({
    id: venue,
    header,
    meta: { label: `${header} matches`, groupStart: true },
    columns: helper.columns([
      helper.group({
        id: `${venue}.results`,
        header: "Results",
        meta: { label: `Results (${VENUE_NAME[venue]})`, groupStart: true },
        columns: resultColumns(venue),
      }),
      helper.group({
        id: `${venue}.goals`,
        header: "Goals",
        meta: { label: `Goals (${VENUE_NAME[venue]})`, subgroupStart: true },
        columns: helper.columns([...goalColumns(venue), ...streakColumns(venue)]),
      }),
    ]),
  });
}

export const columns = helper.columns([
  helper.accessor("team", {
    id: "team",
    header: "Team",
    meta: { label: "Team", noLine: true },
    sortFn: (a, b) => compareText(a.original.team, b.original.team),
    sortDescFirst: false,
    cell: (ctx) => <TeamName team={ctx.row.original} />,
  }),
  helper.accessor((t) => orUndefined(t.all.points), {
    id: DEFAULT_SORT_ID,
    header: "P",
    // No line: the sticky team column's own edge is already there.
    meta: { label: "Points", abbr: "Points", numeric: true, noLine: true },
    cell: (ctx) => ctx.row.original.all.points ?? MISSING,
    sortFn: (a, b) => comparePoints(a.original, b.original),
    sortUndefined: "last",
    sortDescFirst: true,
  }),
  venueGroup("all", "Overall"),
  venueGroup("home", "Home"),
  venueGroup("away", "Away"),
  helper.group({
    id: "last",
    header: "Last Match",
    meta: { label: "Last match", groupStart: true },
    columns: helper.columns([
      helper.accessor((t) => t.last_match?.date, {
        id: "last_match",
        header: "Opponent And Score",
        meta: { label: "Opponent And Score of the last match (sorts by date)", groupStart: true },
        cell: (ctx) => {
          const match = ctx.row.original.last_match;
          if (!match) return "–";
          return (
            <span className="whitespace-nowrap">
              {opponentLabel(match)}{" "}
              <span className="font-semibold tabular-nums">{scoreLabel(match)}</span>
            </span>
          );
        },
        sortFn: (a, b, id) => compareText(String(a.getValue(id)), String(b.getValue(id))),
        sortUndefined: "last",
        sortDescFirst: true,
      }),
    ]),
  }),
]);

/** Every sortable leaf column id, for validating `?sort=` from the URL. */
export const SORTABLE_IDS: ReadonlySet<string> = new Set(
  collectIds(columns as unknown as ColumnLike[]),
);

type ColumnLike = { id?: string; columns?: ColumnLike[]; enableSorting?: boolean };

function collectIds(defs: ColumnLike[]): string[] {
  return defs.flatMap((def) =>
    def.columns ? collectIds(def.columns) : def.id && def.enableSorting !== false ? [def.id] : [],
  );
}

const VIEW_VENUE: Record<Exclude<TableView, "all">, Venue> = {
  overall: "all",
  home: "home",
  away: "away",
};

/** Which columns a view hides. Team, P and Last Match always show. */
export function hiddenColumns(view: TableView): Record<string, boolean> {
  if (view === "all") return {};
  const shown = VIEW_VENUE[view];
  return Object.fromEntries(
    leafIds(columns as unknown as ColumnLike[])
      .filter((id) => /^(all|home|away)\./.test(id) && !id.startsWith(`${shown}.`))
      .map((id) => [id, false]),
  );
}

function leafIds(defs: ColumnLike[]): string[] {
  return defs.flatMap((def) => (def.columns ? leafIds(def.columns) : def.id ? [def.id] : []));
}
