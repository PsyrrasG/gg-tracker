/**
 * Sorting for the team table: the URL query format, and comparators that keep missing
 * values last in both directions.
 */
import type { SortingState } from "@tanstack/react-table";

export const DEFAULT_SORT_ID = "team";

/** The default view: teams A→Z. Represented in the URL by no sort params at all. */
export const DEFAULT_SORTING: SortingState = [{ id: DEFAULT_SORT_ID, desc: false }];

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
 * Sorting state → query params, keeping any other params. The default (team A→Z) and
 * an empty sort remove `sort` and `dir`, so plain links stay plain.
 */
export function sortToSearch(sorting: SortingState, current: URLSearchParams): URLSearchParams {
  const next = new URLSearchParams(current);
  const first = sorting[0];
  const isDefault = first === undefined || (first.id === DEFAULT_SORT_ID && !first.desc);
  if (isDefault) {
    next.delete("sort");
    next.delete("dir");
  } else {
    next.set("sort", first.id);
    next.set("dir", first.desc ? "desc" : "asc");
  }
  return next;
}

/** A number, or undefined when the value is missing (sorted last via `sortUndefined`). */
export function orUndefined(value: number | null): number | undefined {
  return value === null ? undefined : value;
}

/** Compare numbers. Missing values never reach this: `sortUndefined: "last"` handles them. */
export function compareNumbers(a: number, b: number): number {
  return a - b;
}

/** Compare text the way people read team names: case- and accent-insensitive. */
export function compareText(a: string, b: string): number {
  return a.localeCompare(b, "en", { sensitivity: "base" });
}
