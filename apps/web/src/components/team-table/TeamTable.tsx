import { flexRender, type SortingState, type Updater, useTable } from "@tanstack/react-table";
import { useId } from "react";
import type { League, TeamStats } from "../../types/generated.ts";
import { COL_LINE, HEAD_LINE, SUBGROUP_LINE } from "../tableLines.ts";
import { Last5Heading, StackedHeading } from "./cells.tsx";
import { type ColumnMeta, columns, features, hiddenColumns } from "./columns.tsx";
import { TeamLinkLeague } from "./TeamName.tsx";
import type { TableView } from "./view.ts";

type Props = {
  leagueName: string;
  /** Link team names to their team pages in this league (needs a router). */
  leagueCode?: League;
  teams: TeamStats[];
  /** Every column group, or only one. Sorting by a hidden column still applies. */
  view?: TableView;
  sorting: SortingState;
  onSortingChange: (sorting: SortingState) => void;
};

type AriaSort = "ascending" | "descending" | "none";

/** One left border per cell: a group's, the Goals sub-group's, or the light column line. */
function borderClasses(meta: ColumnMeta | undefined): string {
  if (meta?.groupStart) return "border-l-2 border-l-slate-400";
  if (meta?.subgroupStart) return SUBGROUP_LINE;
  if (meta?.noLine) return "";
  return COL_LINE;
}

type ColumnNode = { id: string; parent?: ColumnNode | undefined };

/** The ids of the group and sub-group headers above a column, outermost first. */
function parentHeaders(
  column: ColumnNode,
  headerId: (columnId: string) => string,
): string | undefined {
  const ids: string[] = [];
  for (let up = column.parent; up; up = up.parent) ids.unshift(headerId(up.id));
  return ids.length > 0 ? ids.join(" ") : undefined;
}

/** Sticky first column: it needs its own background so scrolled cells don't show through. */
// The team column stays put when the table scrolls sideways. Its edge is an inset
// shadow: with border-collapse, a border would stay behind instead of moving with it.
const STICKY = "sticky left-0 z-10 shadow-[inset_-2px_0_0_var(--color-slate-400)]";

/**
 * The per-league team table. A real <table> with three header rows: group (Overall),
 * sub-group (Results) and column. `scope` alone is unreliable with two group levels, so
 * each cell also lists its headers by id. Sortable columns carry aria-sort and a <button>, so sorting works with a keyboard. Sorting is
 * controlled by the parent (it lives in the URL).
 */
export function TeamTable({
  leagueName,
  leagueCode,
  teams,
  view = "all",
  sorting,
  onSortingChange,
}: Props) {
  const uid = useId();
  const headerId = (columnId: string) => `${uid}-${columnId}`;
  const table = useTable({
    features,
    columns,
    data: teams,
    state: { sorting, columnVisibility: hiddenColumns(view) },
    onSortingChange: (updater: Updater<SortingState>) => {
      onSortingChange(typeof updater === "function" ? updater(sorting) : updater);
    },
    enableMultiSort: false,
    enableSortingRemoval: false,
  });

  const active = sorting[0];
  const activeColumn = active ? table.getColumn(active.id) : undefined;
  const sortedBy = activeColumn?.columnDef.meta?.label ?? "team";
  const caption = `${leagueName} teams, sorted by ${sortedBy}, ${
    active?.desc ? "high to low" : "low to high"
  }`;

  return (
    // A labelled <section> is a region landmark; it scrolls sideways on narrow screens.
    <section
      aria-label={`${leagueName} team table`}
      // Focusable so keyboard users can scroll it sideways on narrow screens.
      // biome-ignore lint/a11y/noNoninteractiveTabindex: scrollable region must be focusable
      tabIndex={0}
      className="relative overflow-x-auto rounded-lg border border-slate-200 bg-white focus:outline-2 focus:outline-sky-600"
    >
      <table className="w-full min-w-max border-collapse text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-slate-50">
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id} className={HEAD_LINE}>
              {group.headers.map((header) => {
                // Team and P are shallower than the grouped columns: TanStack puts a
                // placeholder above them with rowSpan 3 and gives the real header below
                // rowSpan 0. Skip rowSpan 0, render the rest with their column's
                // header content (placeholders included).
                if (header.rowSpan === 0) return null;
                const column = header.column;
                const meta = column.columnDef.meta;
                const isGroup = header.subHeaders.length > 0 && !header.isPlaceholder;
                const isTeam = column.id === "team";
                const rowSpan = header.rowSpan > 1 ? header.rowSpan : undefined;
                const label = flexRender(column.columnDef.header, header.getContext());

                if (isGroup) {
                  return (
                    <th
                      key={header.id}
                      id={headerId(column.id)}
                      headers={parentHeaders(column, headerId)}
                      scope="colgroup"
                      colSpan={header.colSpan}
                      className={`px-2.5 ${column.parent ? "py-1" : "py-2"} text-left text-sm font-semibold text-slate-700 ${borderClasses(meta)}`}
                    >
                      {label}
                    </th>
                  );
                }

                const canSort = column.getCanSort();
                const sorted = column.getIsSorted();
                const ariaSort: AriaSort =
                  sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : "none";
                return (
                  <th
                    key={header.id}
                    id={headerId(column.id)}
                    headers={parentHeaders(column, headerId)}
                    abbr={meta?.abbr}
                    scope="col"
                    rowSpan={rowSpan}
                    aria-sort={canSort ? ariaSort : undefined}
                    className={`px-1.5 py-1.5 text-left font-medium whitespace-nowrap text-slate-700 ${borderClasses(meta)} ${isTeam ? `${STICKY} bg-slate-50` : ""}`}
                  >
                    {canSort ? (
                      <button
                        type="button"
                        onClick={column.getToggleSortingHandler()}
                        // The name keeps the visible letter as a word (WCAG 2.5.3): "W: Wins (home)".
                        aria-label={`Sort by ${meta?.abbr ? `${column.columnDef.header}: ` : ""}${meta?.label ?? column.id}`}
                        title={meta?.label}
                        className={`inline-flex items-center gap-1 rounded px-1 hover:bg-slate-200 focus-visible:outline-2 focus-visible:outline-sky-600 ${
                          sorted ? "font-semibold text-slate-950" : ""
                        }`}
                      >
                        {meta?.over ? (
                          <StackedHeading over={meta.over} label={label} />
                        ) : meta?.abbr ? (
                          <abbr title={meta.abbr} className="no-underline">
                            {label}
                          </abbr>
                        ) : (
                          label
                        )}
                        <span aria-hidden="true" className="w-3 text-xs">
                          {sorted === "asc" ? "▲" : sorted === "desc" ? "▼" : ""}
                        </span>
                      </button>
                    ) : meta?.last5Order ? (
                      <span title={meta.label}>
                        <Last5Heading label={label} order={meta.last5Order} />
                      </span>
                    ) : (
                      <span title={meta?.label}>{label}</span>
                    )}
                  </th>
                );
              })}
            </tr>
          ))}
        </thead>
        <TeamLinkLeague value={leagueCode ?? null}>
          <tbody>
            {table.getRowModel().rows.map((row) => (
              <tr key={row.id} className="group border-t border-slate-200">
                {row.getVisibleCells().map((cell) => {
                  const meta = cell.column.columnDef.meta;
                  // Every column left-aligned; numbers in tabular figures so they line up.
                  const base = `px-1.5 py-1.5 text-left whitespace-nowrap group-hover:bg-sky-50 ${
                    meta?.numeric ? "tabular-nums" : ""
                  } ${borderClasses(meta)}`;
                  if (cell.column.id === "team") {
                    return (
                      <th
                        key={cell.id}
                        id={headerId(`row-${row.id}`)}
                        headers={headerId("team")}
                        scope="row"
                        className={`${base} ${STICKY} bg-white font-medium group-hover:bg-sky-50`}
                      >
                        <table.FlexRender cell={cell} />
                      </th>
                    );
                  }
                  return (
                    <td
                      key={cell.id}
                      headers={[
                        headerId(`row-${row.id}`),
                        parentHeaders(cell.column, headerId),
                        headerId(cell.column.id),
                      ]
                        .filter(Boolean)
                        .join(" ")}
                      className={base}
                    >
                      <table.FlexRender cell={cell} />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </TeamLinkLeague>
      </table>
    </section>
  );
}
