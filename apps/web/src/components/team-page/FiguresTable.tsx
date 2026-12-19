import type { ReactNode } from "react";
import { perMatch, wholePct } from "../../format.ts";
import type { TeamStats, VenueStats } from "../../types/generated.ts";
import { COL_LINE, HEAD_LINE } from "../tableLines.ts";
import { RunPill, StreakValue } from "../team-table/cells.tsx";

const VIEWS = [
  ["all", "All"],
  ["home", "Home"],
  ["away", "Away"],
] as const;

type Row = { label: string; cell: (v: VenueStats) => ReactNode };

/**
 * The same figures and formatting as the team table, one row per measure. No last-5
 * row: the results table below shows every outcome, newest first.
 */
const ROWS: Row[] = [
  { label: "Matches", cell: (v) => v.matches },
  { label: "GG–NG", cell: (v) => `${v.gg}–${v.ng}` },
  { label: "GG %", cell: (v) => wholePct(v.gg_pct) },
  {
    label: "Goals for (per match)",
    cell: (v) => `${v.goals_for} (${perMatch(v.goals_for_per_match)})`,
  },
  {
    label: "Goals against (per match)",
    cell: (v) => `${v.goals_against} (${perMatch(v.goals_against_per_match)})`,
  },
  { label: "Current run", cell: (v) => <RunPill run={v.current_run} /> },
  {
    label: "In a row without scoring",
    cell: (v) => <StreakValue value={v.no_score_streak} />,
  },
  {
    label: "In a row without conceding",
    cell: (v) => <StreakValue value={v.no_concede_streak} />,
  },
];

export function FiguresTable({ team }: { team: TeamStats }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="w-full text-sm">
        <caption className="sr-only">{team.team}: all, home and away figures this season</caption>
        <thead className="bg-slate-50 text-slate-600">
          <tr className={HEAD_LINE}>
            <th scope="col" className="px-2 py-2 sm:px-3 text-left font-medium">
              <span className="sr-only">Measure</span>
            </th>
            {VIEWS.map(([key, label]) => (
              <th
                key={key}
                scope="col"
                className={`px-2 py-2 sm:px-3 text-right font-medium ${COL_LINE}`}
              >
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ROWS.map((row) => (
            <tr key={row.label} className="border-t border-slate-100">
              <th scope="row" className="px-2 py-1.5 sm:px-3 text-left font-normal text-slate-700">
                {row.label}
              </th>
              {VIEWS.map(([key]) => (
                <td
                  key={key}
                  className={`px-2 py-1.5 text-right tabular-nums whitespace-nowrap sm:px-3 ${COL_LINE}`}
                >
                  <span className="inline-flex justify-end">{row.cell(team[key])}</span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
