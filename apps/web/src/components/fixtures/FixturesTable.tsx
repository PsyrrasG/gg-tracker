import type { DateGroup, Side, SideCell } from "../../data/fixtures.ts";
import { sideCells } from "../../data/fixtures.ts";
import { COL_LINE, HEAD_LINE } from "../tableLines.ts";
import { Last5Heading } from "../team-table/cells.tsx";
import { CellValue, FixtureTeamName, Kickoff, longLabel, shortLabel, sideName } from "./parts.tsx";

/** Columns on each side: Pos, M and two groups of four. */
const SIDE_COLUMNS = 10;
/** Both sides plus the fixture in the centre. */
export const TABLE_COLUMNS = 2 * SIDE_COLUMNS + 1;

const GROUP_BORDER = {
  home: "border-l-2 border-l-slate-300",
  away: "border-r-2 border-r-slate-300",
};

/**
 * Thick borders between groups, mirrored: on the left they start each group (its
 * "For" column), on the right they end it (also its "For" column). Every other cell
 * gets the light column line, except the row's first (the home Pos).
 */
function borderFor(cell: SideCell, side: Side): string {
  if (cell.kind === "for") {
    // The away side's group border is on the right, so its left still gets the line.
    return side === "home" ? GROUP_BORDER.home : `${GROUP_BORDER.away} ${COL_LINE}`;
  }
  if (side === "home" && cell.kind === "pos") return "";
  return COL_LINE;
}

/** Mirrored alignment: the home side reads towards the fixture, the away side away from it. */
const ALIGN: Record<Side, { text: string; justify: string }> = {
  home: { text: "text-right", justify: "justify-end" },
  away: { text: "text-left", justify: "justify-start" },
};

/** The header's first row: Pos, M, the group labels, the fixture, then the mirror. */
function GroupHeaders({ side }: { side: Side }) {
  const groups: { scope: "all" | Side; label: string }[] =
    side === "home"
      ? [
          { scope: "all", label: "Overall" },
          { scope: "home", label: "Home" },
        ]
      : [
          { scope: "away", label: "Away" },
          { scope: "all", label: "Overall" },
        ];
  const single = (cell: SideCell) => (
    <th
      key={cell.id}
      scope="col"
      rowSpan={2}
      title={longLabel(cell)}
      className={`px-[3px] py-1 align-bottom text-xs font-medium text-slate-700 ${ALIGN[side].text} ${borderFor(cell, side)}`}
    >
      {shortLabel(cell)}
      <span className="sr-only">, {sideName(side)}</span>
    </th>
  );
  const [pos, matches] = sideCells(null, "home");
  const groupCells = groups.map((g) => (
    <th
      key={g.scope}
      scope="colgroup"
      colSpan={4}
      className={`px-1 pt-1.5 ${ALIGN[side].text} text-[11px] font-semibold tracking-wide text-slate-700 uppercase ${GROUP_BORDER[side]} ${side === "away" ? COL_LINE : ""}`}
    >
      <span className="sr-only">{sideName(side)}, </span>
      {g.label}
    </th>
  ));
  if (!pos || !matches) return null;
  return side === "home" ? (
    <>
      {single(pos)}
      {single(matches)}
      {groupCells}
    </>
  ) : (
    <>
      {groupCells}
      {single(matches)}
      {single(pos)}
    </>
  );
}

/** The header's second row: the column names of the four groups. */
function ColumnHeaders({ side }: { side: Side }) {
  const cells = sideCells(null, side).filter((c) => c.kind !== "pos" && c.kind !== "matches");
  return (
    <>
      {cells.map((cell) => (
        <th
          key={cell.id}
          scope="col"
          title={longLabel(cell)}
          className={`px-[3px] pb-1 ${ALIGN[side].text} text-xs font-medium whitespace-nowrap text-slate-700 ${borderFor(cell, side)}`}
        >
          {cell.kind === "last5" ? (
            <Last5Heading label={shortLabel(cell)} order={cell.order} />
          ) : (
            shortLabel(cell)
          )}
          <span className="sr-only">
            {" "}
            ({sideName(side)}, {longLabel(cell)})
          </span>
        </th>
      ))}
    </>
  );
}

type Props = {
  groups: DateGroup[];
  caption: string;
  /** Undefined: the visitor's time zone. */
  timeZone?: string;
};

/**
 * The wide layout: one row per fixture, the home team's figures on the left, the away
 * team's mirrored on the right, the fixture in the centre. A real table: scoped group
 * and column headers, a row header per fixture, a row-group header per date.
 */
export function FixturesTable({ groups, caption, timeZone }: Props) {
  return (
    <section
      aria-label="Fixtures table"
      // Focusable in case it ever has to scroll sideways (it fits from 1280 px).
      // biome-ignore lint/a11y/noNoninteractiveTabindex: scrollable region must be focusable
      tabIndex={0}
      className="relative overflow-x-auto rounded-lg border border-slate-200 bg-white focus:outline-2 focus:outline-sky-600"
    >
      <table className="w-full border-collapse text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-slate-50">
          <tr className={HEAD_LINE}>
            <GroupHeaders side="home" />
            <th
              scope="col"
              rowSpan={2}
              className="border-x-2 border-x-slate-300 px-2 py-1 text-center align-bottom text-xs font-medium text-slate-700"
            >
              Kick-off and fixture
            </th>
            <GroupHeaders side="away" />
          </tr>
          <tr className={HEAD_LINE}>
            <ColumnHeaders side="home" />
            <ColumnHeaders side="away" />
          </tr>
        </thead>
        {groups.map((group) => (
          <tbody key={group.key}>
            <tr className="border-t-2 border-slate-200 bg-slate-100">
              <th
                scope="rowgroup"
                colSpan={TABLE_COLUMNS}
                className="px-2 py-1 text-left text-sm font-semibold text-slate-800"
              >
                {group.heading}
              </th>
            </tr>
            {group.rows.map(({ fixture, home, away }) => (
              <tr
                key={`${fixture.kickoff}-${fixture.home.slug}-${fixture.away.slug}`}
                className="border-t border-slate-200 hover:bg-sky-50"
              >
                {sideCells(home, "home").map((cell) => (
                  <td
                    key={cell.id}
                    className={`px-[3px] py-1.5 ${ALIGN.home.text} whitespace-nowrap tabular-nums ${borderFor(cell, "home")}`}
                  >
                    <span className={`inline-flex ${ALIGN.home.justify}`}>
                      <CellValue cell={cell} compact />
                    </span>
                  </td>
                ))}
                <th
                  scope="row"
                  className="min-w-36 border-x-2 border-x-slate-300 px-2 py-1 text-center font-normal"
                >
                  <div className="text-xs text-slate-700">
                    <Kickoff fixture={fixture} {...(timeZone ? { timeZone } : {})} />
                  </div>
                  <div className="text-sm leading-snug">
                    <FixtureTeamName side={fixture.home} stats={home} />{" "}
                    <span className="text-slate-500">vs</span>{" "}
                    <FixtureTeamName side={fixture.away} stats={away} />
                  </div>
                </th>
                {sideCells(away, "away").map((cell) => (
                  <td
                    key={cell.id}
                    className={`px-[3px] py-1.5 ${ALIGN.away.text} whitespace-nowrap tabular-nums ${borderFor(cell, "away")}`}
                  >
                    <span className={`inline-flex ${ALIGN.away.justify}`}>
                      <CellValue cell={cell} compact />
                    </span>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </section>
  );
}
