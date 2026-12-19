/**
 * The team table's columns, in the brief's order:
 * All matches + GG/NG | In a row without… | Home matches + GG/NG | Away matches + GG/NG
 * | Last match. Accessors return full-precision numbers (or undefined when missing);
 * cells format for display.
 */
import {
  createColumnHelper,
  createSortedRowModel,
  rowSortingFeature,
  tableFeatures,
} from "@tanstack/react-table";
import type { Last5Order } from "../../data/fixtures.ts";
import { opponentLabel, perMatch, runKey, scoreLabel, wholePct } from "../../format.ts";
import type { TeamStats, VenueStats } from "../../types/generated.ts";
import { Last5Chips, RunPill, StreakValue } from "./cells.tsx";
import { compareNumbers, compareText, DEFAULT_SORT_ID, orUndefined } from "./sorting.ts";
import { TeamName } from "./TeamName.tsx";

export type ColumnMeta = {
  /** Thick left border: the first column of a group. */
  groupStart?: boolean;
  /** Dashed left border: the home/away "w/o" columns start here. */
  dashedStart?: boolean;
  /** No light column line on the left: the team column, and what sits beside its edge. */
  noLine?: boolean;
  /** A number column: tabular figures, so digits line up. */
  numeric?: boolean;
  /** Full name for the caption and the sort button's label, e.g. "GG % (home)". */
  label: string;
  /** A Last 5 column: the header shows this order's direction under its label. */
  last5Order?: Last5Order;
};

export const features = tableFeatures({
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

/** M, For, Against, GG %, Current run, Last 5 for one venue. */
function matchColumns(venue: Venue, opts: { groupStart: boolean; noLine?: boolean }) {
  const pick = (t: TeamStats) => t[venue];
  const name = VENUE_NAME[venue];
  const m = stat(venue, "matches", "M", `Matches (${name})`);
  const gf = stat(venue, "goals_for_per_match", "For", `Goals for per match (${name})`);
  const ga = stat(venue, "goals_against_per_match", "Against", `Goals against per match (${name})`);
  const gg = stat(venue, "gg_pct", "GG %", `GG % (${name})`);
  const run = stat(venue, "current_run", "Current run", `Current run (${name})`);
  const last5 = stat(venue, "last5", "Last 5", `Last 5 (${name})`);
  return helper.columns([
    helper.accessor((t) => pick(t).matches, {
      id: m.id,
      header: m.header,
      meta: {
        label: m.label,
        numeric: true,
        groupStart: opts.groupStart,
        ...(opts.noLine ? { noLine: true } : {}),
      },
      ...numberSort,
    }),
    helper.accessor((t) => orUndefined(pick(t).goals_for_per_match), {
      id: gf.id,
      header: gf.header,
      meta: { label: gf.label, numeric: true },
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

/** "W/o scoring" and "w/o conceding" counts for one venue. */
function streakColumns(venue: Venue, opts: { first: "groupStart" | "dashedStart" }) {
  const pick = (t: TeamStats) => t[venue];
  const name = VENUE_NAME[venue];
  const short = venue === "all";
  return helper.columns([
    helper.accessor((t) => pick(t).no_score_streak, {
      id: `${venue}.no_score_streak`,
      header: short ? "scoring" : "w/o scoring",
      meta: {
        // The accessible name must contain the visible header (WCAG 2.5.3).
        label: `${short ? "" : "w/o scoring: "}Matches in a row without scoring (${name})`,
        numeric: true,
        [opts.first]: true,
      },
      cell: (ctx) => <StreakValue value={pick(ctx.row.original).no_score_streak} />,
      ...numberSort,
    }),
    helper.accessor((t) => pick(t).no_concede_streak, {
      id: `${venue}.no_concede_streak`,
      header: short ? "conceding" : "w/o conceding",
      meta: {
        label: `${short ? "" : "w/o conceding: "}Matches in a row without conceding (${name})`,
        numeric: true,
      },
      cell: (ctx) => <StreakValue value={pick(ctx.row.original).no_concede_streak} />,
      ...numberSort,
    }),
  ]);
}

export const columns = helper.columns([
  helper.accessor("team", {
    id: DEFAULT_SORT_ID,
    header: "Team",
    meta: { label: "Team", noLine: true },
    sortFn: (a, b) => compareText(a.original.team, b.original.team),
    sortDescFirst: false,
    cell: (ctx) => <TeamName team={ctx.row.original} />,
  }),
  helper.group({
    id: "all",
    header: "All matches + GG/NG",
    // No groupStart: the sticky team column's own edge separates this group.
    meta: { label: "All matches", noLine: true },
    columns: matchColumns("all", { groupStart: false, noLine: true }),
  }),
  helper.group({
    id: "streaks",
    header: "In a row without…",
    meta: { label: "In a row without", groupStart: true },
    columns: streakColumns("all", { first: "groupStart" }),
  }),
  helper.group({
    id: "home",
    header: "Home matches + GG/NG",
    meta: { label: "Home matches", groupStart: true },
    columns: helper.columns([
      ...matchColumns("home", { groupStart: true }),
      ...streakColumns("home", { first: "dashedStart" }),
    ]),
  }),
  helper.group({
    id: "away",
    header: "Away matches + GG/NG",
    meta: { label: "Away matches", groupStart: true },
    columns: helper.columns([
      ...matchColumns("away", { groupStart: true }),
      ...streakColumns("away", { first: "dashedStart" }),
    ]),
  }),
  helper.group({
    id: "last",
    header: "Last match",
    meta: { label: "Last match", groupStart: true },
    columns: helper.columns([
      helper.accessor((t) => t.last_match?.date, {
        id: "last_match",
        header: "Opponent and score",
        meta: { label: "Opponent and score of the last match (sorts by date)", groupStart: true },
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
