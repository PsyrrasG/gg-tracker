import { useId } from "react";
import {
  Bar,
  BarChart,
  type BarShapeProps,
  CartesianGrid,
  Rectangle,
  ReferenceLine,
  Tooltip,
  type TooltipContentProps,
  XAxis,
  YAxis,
} from "recharts";
import { leaguePct, wholePct } from "../../format.ts";
import type { MatchdayStats } from "../../types/generated.ts";
import { CHART_FOCUS } from "../charts/focus.ts";
import { COL_LINE, HEAD_LINE } from "../tableLines.ts";
import { chartSummary, tooltipLines } from "./text.ts";

// The site's accent blue: 4:1 on white, above the 3:1 that graphics need (WCAG 1.4.11).
const BAR = "var(--color-sky-600)";
const BAR_EDGE = "var(--color-sky-800)";
// Darker than the text around it, because the line also crosses the bars.
const AVERAGE = "var(--color-slate-900)";

/** Diagonal stripes for a matchday not every team has played yet. */
function Hatch({ id }: { id: string }) {
  return (
    <pattern
      id={id}
      width="6"
      height="6"
      patternUnits="userSpaceOnUse"
      patternTransform="rotate(45)"
    >
      <rect width="6" height="6" fill="white" />
      <rect width="3" height="6" fill={BAR} />
    </pattern>
  );
}

function MatchdayTooltip({ active, payload }: TooltipContentProps) {
  const day = payload?.[0]?.payload as MatchdayStats | undefined;
  if (!active || !day) return null;
  const [first, ...rest] = tooltipLines(day);
  return (
    <div className="rounded-md border border-slate-200 bg-white px-3 py-2 text-xs shadow-sm">
      <p className="font-semibold text-slate-900">{first}</p>
      {rest.map((line) => (
        <p key={line} className="text-slate-600">
          {line}
        </p>
      ))}
    </div>
  );
}

/** A small legend swatch drawn with the same fills as the bars. */
function Swatch({ fill, children }: { fill: string; children?: React.ReactNode }) {
  return (
    <svg width="14" height="14" aria-hidden="true" className="shrink-0">
      {children}
      <rect x="0.5" y="0.5" width="13" height="13" fill={fill} stroke={BAR_EDGE} />
    </svg>
  );
}

function DataTable({ days }: { days: readonly MatchdayStats[] }) {
  return (
    <table className="mt-2 w-full text-xs tabular-nums">
      <caption className="sr-only">GG % by matchday</caption>
      <thead className="text-slate-500">
        <tr className={HEAD_LINE}>
          <th scope="col" className="px-1 py-1 text-left font-medium">
            Matchday
          </th>
          <th scope="col" className={`px-1 py-1 text-left font-medium ${COL_LINE}`}>
            GG %
          </th>
          <th scope="col" className={`px-1 py-1 text-left font-medium ${COL_LINE}`}>
            GG matches
          </th>
          <th scope="col" className={`px-1 py-1 text-left font-medium ${COL_LINE}`}>
            Matches
          </th>
          <th scope="col" className={`px-1 py-1 text-left font-medium ${COL_LINE}`}>
            Teams Played
          </th>
        </tr>
      </thead>
      <tbody>
        {days.map((d) => (
          <tr key={d.matchday} className="border-t border-slate-100">
            <th scope="row" className="px-1 py-1 text-left font-normal">
              {d.matchday}
            </th>
            <td className={`px-1 py-1 text-left ${COL_LINE}`}>{wholePct(d.gg_pct)}%</td>
            <td className={`px-1 py-1 text-left ${COL_LINE}`}>{d.gg}</td>
            <td className={`px-1 py-1 text-left ${COL_LINE}`}>{d.matches}</td>
            <td className={`px-1 py-1 text-left ${COL_LINE}`}>
              {d.teams_done} of {d.teams}
              {d.complete ? "" : " (not complete)"}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

type Props = { days: MatchdayStats[]; seasonPct: number };

/**
 * GG % per matchday as bars, with the season GG % as a dashed line. Bars for
 * matchdays not every team has played are hatched. The chart is an image to screen
 * readers, labelled with a summary; "Show data" has the numbers as a table. Focus the
 * chart and use the arrow keys to step through the bars and their tooltips.
 */
export function MatchdayChart({ days, seasonPct }: Props) {
  const headingId = useId();
  const hatchId = `hatch-${useId().replace(/[^\w-]/g, "")}`;
  const summary = chartSummary(days, seasonPct);
  const hasIncomplete = days.some((d) => !d.complete);

  return (
    <section
      aria-labelledby={headingId}
      className="flex min-w-0 flex-col rounded-lg border border-slate-200 bg-white p-4"
    >
      <h2 id={headingId} className="text-sm font-semibold text-slate-900">
        GG % By Matchday
      </h2>
      {days.length === 0 ? (
        <p className="mt-3 text-sm text-slate-600">No matches have been played yet.</p>
      ) : (
        <>
          <div className={`mt-2 h-44 ${CHART_FOCUS}`}>
            <BarChart
              responsive
              style={{ width: "100%", height: "100%" }}
              data={days}
              margin={{ top: 4, right: 4, bottom: 0, left: -16 }}
              role="img"
              aria-label={summary}
            >
              <defs>
                <Hatch id={hatchId} />
              </defs>
              <CartesianGrid vertical={false} stroke="var(--color-slate-200)" />
              <XAxis dataKey="matchday" tickLine={false} tick={{ fontSize: 11 }} />
              <YAxis
                domain={[0, 100]}
                ticks={[0, 25, 50, 75, 100]}
                tickFormatter={(v: number) => `${v}%`}
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11 }}
              />
              <Tooltip
                content={MatchdayTooltip}
                cursor={{ fill: "var(--color-slate-100)" }}
                isAnimationActive={false}
              />
              <Bar
                dataKey="gg_pct"
                isAnimationActive={false}
                shape={(props: BarShapeProps) => {
                  const day = props.payload as MatchdayStats;
                  return (
                    <Rectangle
                      {...props}
                      fill={day.complete ? BAR : `url(#${hatchId})`}
                      stroke={day.complete ? "none" : BAR_EDGE}
                    />
                  );
                }}
              />
              <ReferenceLine
                y={seasonPct}
                stroke={AVERAGE}
                strokeDasharray="5 4"
                strokeWidth={1.5}
              />
            </BarChart>
          </div>
          <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
            <li className="flex items-center gap-1.5">
              <Swatch fill={BAR} />
              Complete Matchday
            </li>
            {hasIncomplete && (
              <li className="flex items-center gap-1.5">
                <Swatch fill={`url(#${hatchId}-legend)`}>
                  <defs>
                    <Hatch id={`${hatchId}-legend`} />
                  </defs>
                </Swatch>
                Not complete yet: some teams haven&apos;t played it
              </li>
            )}
            <li className="flex items-center gap-1.5">
              <svg width="18" height="14" aria-hidden="true" className="shrink-0">
                <line
                  x1="0"
                  y1="7"
                  x2="18"
                  y2="7"
                  stroke={AVERAGE}
                  strokeDasharray="5 4"
                  strokeWidth="1.5"
                />
              </svg>
              Season GG % ({leaguePct(seasonPct)}%)
            </li>
          </ul>
          <details className="mt-2 text-xs">
            <summary className="cursor-pointer text-slate-700 hover:text-slate-950">
              Show Data
            </summary>
            <DataTable days={days} />
          </details>
        </>
      )}
    </section>
  );
}
