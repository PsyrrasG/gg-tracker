/**
 * The findings page's charts, in their own lazily loaded chunk (Recharts is large).
 * Each chart is an image to screen readers, labelled with a summary, keeps keyboard
 * tooltips, and has a "Show data" table with the numbers.
 */
import { useId } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ErrorBar,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  Tooltip,
  type TooltipContentProps,
  XAxis,
  YAxis,
} from "recharts";
import { ratePct } from "../../format.ts";
import type { RuleFinding } from "../../types/generated.ts";
import { CHART_FOCUS } from "../charts/focus.ts";
import { COL_LINE, HEAD_LINE } from "../tableLines.ts";
import { type Row, RULE_LABELS, rowDetail } from "./text.ts";

const BAR = "var(--color-emerald-500)";
const WHISKER = "var(--color-slate-900)";
const REFERENCE = "var(--color-slate-700)";

type Point = { label: string; pct: number | null; err: [number, number] | null; row: Row };

function points(rows: readonly Row[]): Point[] {
  return rows.map((row) => {
    const { rate, interval } = row;
    return {
      label: row.label,
      pct: rate === null ? null : 100 * rate,
      err:
        rate === null || interval === null
          ? null
          : [100 * (rate - interval.low), 100 * (interval.high - rate)],
      row,
    };
  });
}

function RowTooltip({ active, payload, prefix }: TooltipContentProps & { prefix: string }) {
  const point = payload?.[0]?.payload as Point | undefined;
  if (!active || !point) return null;
  return (
    <div className="max-w-64 rounded-md border border-slate-200 bg-white px-3 py-2 text-xs shadow-sm">
      <p className="font-semibold text-slate-900">
        {prefix}
        {point.label}
      </p>
      <p className="text-slate-600">{rowDetail(point.row)}</p>
    </div>
  );
}

const yAxis = (
  <YAxis
    domain={[0, 100]}
    ticks={[0, 25, 50, 75, 100]}
    tickFormatter={(v: number) => `${v}%`}
    tickLine={false}
    axisLine={false}
    tick={{ fontSize: 11 }}
    width={48}
  />
);

function RowsTable({
  rows,
  caption,
  labelHeader,
}: {
  rows: readonly Row[];
  caption: string;
  labelHeader: string;
}) {
  return (
    <table className="mt-2 w-full text-xs tabular-nums">
      <caption className="sr-only">{caption}</caption>
      <thead className="text-slate-500">
        <tr className={HEAD_LINE}>
          <th scope="col" className="px-1 py-1 text-left font-medium">
            {labelHeader}
          </th>
          <th scope="col" className={`px-1 py-1 text-right font-medium ${COL_LINE}`}>
            Rate
          </th>
          <th scope="col" className={`px-1 py-1 text-right font-medium ${COL_LINE}`}>
            95% interval
          </th>
          <th scope="col" className={`px-1 py-1 text-right font-medium ${COL_LINE}`}>
            Hits
          </th>
          <th scope="col" className={`px-1 py-1 text-right font-medium ${COL_LINE}`}>
            Out of
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.label} className="border-t border-slate-100">
            <th scope="row" className="px-1 py-1 text-left font-normal">
              {r.label}
            </th>
            <td className={`px-1 py-1 text-right ${COL_LINE}`}>{ratePct(r.rate)}%</td>
            <td className={`px-1 py-1 text-right ${COL_LINE}`}>
              {r.interval ? `${ratePct(r.interval.low)}–${ratePct(r.interval.high)}%` : "–"}
            </td>
            <td className={`px-1 py-1 text-right ${COL_LINE}`}>{r.hits.toLocaleString("en-GB")}</td>
            <td className={`px-1 py-1 text-right ${COL_LINE}`}>{r.n.toLocaleString("en-GB")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

type BarProps = {
  rows: Row[];
  summary: string;
  /** Caption for the data table, also the chart's subject. */
  caption: string;
  /** Header of the table's first column, e.g. "Blanks in a row". */
  labelHeader: string;
  /** Prefix for the tooltip title, e.g. "After " + "2+". */
  tooltipPrefix: string;
  /** Overall rate (0–1), drawn as a dashed line. */
  reference?: number | undefined;
  /** Text under the x axis. */
  xLabel?: string;
};

/** Bars (0–100 %) with Wilson 95 % whiskers and an optional dashed overall line. */
export function IntervalBarChart({
  rows,
  summary,
  caption,
  labelHeader,
  tooltipPrefix,
  reference,
  xLabel,
}: BarProps) {
  return (
    <figure>
      <div className={`h-56 ${CHART_FOCUS}`}>
        <BarChart
          responsive
          style={{ width: "100%", height: "100%" }}
          data={points(rows)}
          margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
          role="img"
          aria-label={summary}
        >
          <CartesianGrid vertical={false} stroke="var(--color-slate-200)" />
          <XAxis dataKey="label" tickLine={false} tick={{ fontSize: 11 }} interval={0} />
          {yAxis}
          <Tooltip
            content={(props) => <RowTooltip {...props} prefix={tooltipPrefix} />}
            cursor={{ fill: "var(--color-slate-100)" }}
            isAnimationActive={false}
          />
          <Bar dataKey="pct" fill={BAR} isAnimationActive={false} maxBarSize={64}>
            <ErrorBar dataKey="err" width={14} strokeWidth={2} stroke={WHISKER} direction="y" />
          </Bar>
          {reference !== undefined && (
            <ReferenceLine
              y={100 * reference}
              stroke={REFERENCE}
              strokeDasharray="5 4"
              strokeWidth={1.5}
            />
          )}
        </BarChart>
      </div>
      <figcaption className="mt-1 space-y-1 text-xs text-slate-600">
        {xLabel && <p className="text-center">{xLabel}</p>}
        <p>
          Bars: share of observations. Whiskers: 95% interval.
          {reference !== undefined && ` Dashed line: overall ${ratePct(reference)}%.`}
        </p>
      </figcaption>
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer text-slate-700 hover:text-slate-950">Show data</summary>
        <RowsTable rows={rows} caption={caption} labelHeader={labelHeader} />
      </details>
    </figure>
  );
}

const LINES: { id: RuleFinding["id"]; color: string; dash?: string }[] = [
  { id: "baseline", color: "var(--color-slate-500)", dash: "5 4" },
  { id: "season_averages", color: "var(--color-emerald-600)" },
  { id: "after_a_blank", color: "var(--color-amber-600)" },
];

type SeasonPoint = { season: string } & Partial<Record<RuleFinding["id"], number>>;

function SeasonTooltip({ active, payload, label }: TooltipContentProps) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-slate-200 bg-white px-3 py-2 text-xs shadow-sm">
      <p className="font-semibold text-slate-900">{String(label)}</p>
      {payload.map((p) => (
        <p key={String(p.dataKey)} className="text-slate-700">
          {RULE_LABELS[p.dataKey as RuleFinding["id"]]}: {Number(p.value).toFixed(1)}% GG
        </p>
      ))}
    </div>
  );
}

/** GG rate per season for each rule, with the data as a table. */
export function SeasonChart({ rules, summary }: { rules: RuleFinding[]; summary: string }) {
  const tableId = useId();
  const byId = new Map(rules.map((r) => [r.id, r]));
  const seasons = rules[0]?.by_season.map((s) => s.season) ?? [];
  const data: SeasonPoint[] = seasons.map((season, i) => {
    const point: SeasonPoint = { season };
    for (const rule of rules) {
      const rate = rule.by_season[i]?.rate;
      if (rate !== null && rate !== undefined) point[rule.id] = 100 * rate;
    }
    return point;
  });
  return (
    <figure>
      <div className={`h-64 ${CHART_FOCUS}`}>
        <LineChart
          responsive
          style={{ width: "100%", height: "100%" }}
          data={data}
          margin={{ top: 8, right: 12, bottom: 0, left: 0 }}
          role="img"
          aria-label={summary}
        >
          <CartesianGrid vertical={false} stroke="var(--color-slate-200)" />
          <XAxis
            dataKey="season"
            tickLine={false}
            tick={{ fontSize: 11 }}
            tickFormatter={(s: string) => s.slice(2)}
          />
          <YAxis
            domain={[30, 80]}
            ticks={[30, 40, 50, 60, 70, 80]}
            tickFormatter={(v: number) => `${v}%`}
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 11 }}
            width={48}
          />
          <Tooltip content={SeasonTooltip} isAnimationActive={false} />
          <Legend
            formatter={(value: string) => RULE_LABELS[value as RuleFinding["id"]]}
            itemSorter={(item) => LINES.findIndex((l) => l.id === item.dataKey)}
            wrapperStyle={{ fontSize: 12 }}
          />
          {LINES.filter((l) => byId.has(l.id)).map((l) => (
            <Line
              key={l.id}
              dataKey={l.id}
              stroke={l.color}
              strokeWidth={2}
              {...(l.dash ? { strokeDasharray: l.dash } : {})}
              dot={{ r: 2.5 }}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </div>
      <figcaption className="mt-1 text-xs text-slate-600">
        The y axis starts at 30% so the seasons can be told apart. Season labels are the starting
        years (10-11 is 2010-11).
      </figcaption>
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer text-slate-700 hover:text-slate-950">Show data</summary>
        <table className="mt-2 w-full text-xs tabular-nums" aria-describedby={tableId}>
          <caption id={tableId} className="sr-only">
            GG rate by season for each rule (matches picked in brackets)
          </caption>
          <thead className="text-slate-500">
            <tr className={HEAD_LINE}>
              <th scope="col" className="px-1 py-1 text-left font-medium">
                Season
              </th>
              {rules.map((r) => (
                <th
                  key={r.id}
                  scope="col"
                  className={`px-1 py-1 text-right font-medium ${COL_LINE}`}
                >
                  {RULE_LABELS[r.id]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {seasons.map((season, i) => (
              <tr key={season} className="border-t border-slate-100">
                <th scope="row" className="px-1 py-1 text-left font-normal">
                  {season}
                </th>
                {rules.map((r) => {
                  const s = r.by_season[i];
                  return (
                    <td key={r.id} className={`px-1 py-1 text-right ${COL_LINE}`}>
                      {s ? `${ratePct(s.rate)}% (${s.selected.toLocaleString("en-GB")})` : "–"}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
