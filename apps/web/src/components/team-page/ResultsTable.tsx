import { Link } from "react-router";
import { matchDate } from "../../format.ts";
import type { League } from "../../types/generated.ts";
import { COL_LINE, HEAD_LINE } from "../tableLines.ts";
import { OutcomeChip } from "../team-table/cells.tsx";
import type { TeamResult } from "./results.ts";

type Props = {
  teamName: string;
  league: League;
  leagueName: string;
  season: string;
  results: TeamResult[];
};

/** "Wed 2 Dec", with the weekday hidden on narrow screens. */
function MatchDate({ isoDate }: { isoDate: string }) {
  const text = matchDate(isoDate);
  const space = text.indexOf(" ");
  if (space < 0) return <>{text}</>;
  return (
    <>
      <span className="hidden sm:inline">{text.slice(0, space + 1)}</span>
      {text.slice(space + 1)}
    </>
  );
}

/** The team's season results, newest first. Scores are the team's goals first. */
export function ResultsTable({ teamName, league, leagueName, season, results }: Props) {
  if (results.length === 0) {
    return <p className="text-sm text-slate-600">No matches played yet this season.</p>;
  }
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="w-full text-sm">
        <caption className="px-3 pt-2 text-left text-xs text-slate-500">
          {teamName}&apos;s {season} {leagueName} results, newest first. Scores show {teamName}
          &apos;s goals first.
        </caption>
        <thead className="text-slate-600">
          <tr className={HEAD_LINE}>
            <th scope="col" className="px-1.5 py-2 sm:px-3 text-left font-medium">
              Date
            </th>
            <th
              scope="col"
              className={`hidden px-1.5 py-2 sm:px-3 text-right font-medium sm:table-cell ${COL_LINE}`}
            >
              <abbr title="Matchday" className="no-underline">
                MD
              </abbr>
            </th>
            <th scope="col" className={`px-1.5 py-2 sm:px-3 text-left font-medium ${COL_LINE}`}>
              <span aria-hidden="true">H/A</span>
              <span className="sr-only">Home or away</span>
            </th>
            <th scope="col" className={`px-1.5 py-2 sm:px-3 text-left font-medium ${COL_LINE}`}>
              Opponent
            </th>
            <th scope="col" className={`px-1.5 py-2 sm:px-3 text-right font-medium ${COL_LINE}`}>
              Score
            </th>
            <th scope="col" className={`px-1.5 py-2 sm:px-3 text-left font-medium ${COL_LINE}`}>
              GG/NG
            </th>
          </tr>
        </thead>
        <tbody>
          {results.map((r) => (
            <tr
              key={`${r.date}-${r.opponent.slug}`}
              className="border-t border-slate-100 hover:bg-sky-50"
            >
              <th
                scope="row"
                className="px-1.5 py-1.5 sm:px-3 text-left font-normal whitespace-nowrap"
              >
                <time dateTime={r.date}>
                  <MatchDate isoDate={r.date} />
                </time>
              </th>
              <td
                className={`hidden px-1.5 py-1.5 sm:px-3 text-right tabular-nums text-slate-600 sm:table-cell ${COL_LINE}`}
              >
                {r.matchday}
              </td>
              <td className={`px-1.5 py-1.5 sm:px-3 ${COL_LINE}`}>
                <span aria-hidden="true">{r.venue === "home" ? "H" : "A"}</span>
                <span className="sr-only">{r.venue === "home" ? "Home" : "Away"}</span>
              </td>
              <td className={`px-1.5 py-1.5 sm:px-3 ${COL_LINE}`}>
                <Link
                  to={`/league/${league}/team/${r.opponent.slug}`}
                  className="underline decoration-slate-300 underline-offset-2 hover:decoration-slate-900 focus-visible:rounded-sm focus-visible:outline-2 focus-visible:outline-sky-600"
                >
                  {r.opponent.name}
                </Link>
              </td>
              <td
                className={`px-1.5 py-1.5 sm:px-3 text-right font-medium tabular-nums whitespace-nowrap ${COL_LINE}`}
              >
                {r.goalsFor}–{r.goalsAgainst}
              </td>
              <td className={`px-1.5 py-1.5 sm:px-3 ${COL_LINE}`}>
                <OutcomeChip outcome={r.outcome} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
