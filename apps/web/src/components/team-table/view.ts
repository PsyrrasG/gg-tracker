/** Which column groups the team table shows, kept in the URL as `?view=`. */
export type TableView = "all" | "overall" | "home" | "away";

export const VIEWS: readonly { id: TableView; label: string }[] = [
  { id: "all", label: "All Groups" },
  { id: "overall", label: "Overall" },
  { id: "home", label: "Home" },
  { id: "away", label: "Away" },
];

/** `?view=overall|home|away`. Anything else, or nothing: every group. */
export function parseView(search: URLSearchParams): TableView {
  const view = search.get("view");
  return view === "overall" || view === "home" || view === "away" ? view : "all";
}

/** View → query params, keeping the others. Every group (the default) removes `view`. */
export function viewToSearch(view: TableView, current: URLSearchParams): URLSearchParams {
  const next = new URLSearchParams(current);
  if (view === "all") next.delete("view");
  else next.set("view", view);
  return next;
}
