/**
 * Sorting for the team table: the URL query format, and comparators that keep missing
 * values last in both directions.
 */
import type { SortingState } from "@tanstack/react-table";
import type { TeamStats } from "../../types/generated.ts";

export const DEFAULT_SORT_ID = "points";

/** The default: points, high to low. Represented in the URL by no sort params at all. */
export const DEFAULT_SORTING: SortingState = [{ id: DEFAULT_SORT_ID, desc: true }];

/** Is this the default sort (the league-table order)? */
export function isDefaultSort(sorting: SortingState): boolean {
  const first = sorting[0];
  return first === undefined || (first.id === DEFAULT_SORT_ID && first.desc);
}

/** `?sort=<columnId>&dir=asc|desc` → sorting state. Anything invalid → the default. */
export function parseSort(search: URLSearchParams, validIds: ReadonlySet<string>): SortingState {
  const id = search.get("sort");
  const dir = search.get("dir");
  if (id === null || !validIds.has(id) || (dir !== "asc" && dir !== "desc")) {
    return DEFAULT_SORTING;
  }
  return [{ id, desc: dir === "desc" }];
}

/**
 * Sorting state → query params, keeping any other params. The default (points, high to low) and
 * an empty sort remove `sort` and `dir`, so plain links stay plain.
 */
export function sortToSearch(sorting: SortingState, current: URLSearchParams): URLSearchParams {
  const next = new URLSearchParams(current);
  const first = sorting[0];
  if (first === undefined || isDefaultSort(sorting)) {
    next.delete("sort");
    next.delete("dir");
  } else {
    next.set("sort", first.id);
    next.set("dir", first.desc ? "desc" : "asc");
  }
  return next;
}

/**
 * Low to high by points, then goal difference, goals for, and team Z→A, so that the
 * default high-to-low order is the league table with equal teams A→Z. Teams without
 * points (data from before the field existed) compare equal and keep the file's A→Z.
 */
export function comparePoints(a: TeamStats, b: TeamStats): number {
  const [x, y] = [a.all, b.all];
  if (x.points == null || y.points == null) return 0;
  return (
    x.points - y.points ||
    (x.goal_difference ?? 0) - (y.goal_difference ?? 0) ||
    x.goals_for - y.goals_for ||
    compareText(b.team, a.team)
  );
}

/** A number, or undefined when the value is missing (sorted last via `sortUndefined`). */
export function orUndefined(value: number | null | undefined): number | undefined {
  return value ?? undefined;
}

/** Compare numbers. Missing values never reach this: `sortUndefined: "last"` handles them. */
export function compareNumbers(a: number, b: number): number {
  return a - b;
}

/** Compare text the way people read team names: case- and accent-insensitive. */
export function compareText(a: string, b: string): number {
  return a.localeCompare(b, "en", { sensitivity: "base" });
}
