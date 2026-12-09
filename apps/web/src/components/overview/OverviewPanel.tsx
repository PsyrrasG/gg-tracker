import { useId } from "react";
import { averageRun, leagueGoalsPerMatch, leaguePct, MISSING, wholePct } from "../../format.ts";
import type { LeagueOverview, RunRecord } from "../../types/generated.ts";
import { holdersLabel } from "./text.ts";

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="font-semibold tabular-nums text-slate-900">{children}</dd>
    </div>
  );
}

function Longest({ record }: { record: RunRecord | null }) {
  if (record === null) return <>{MISSING}</>;
  return (
    <>
      {record.longest}{" "}
      <span className="font-normal text-slate-600">({holdersLabel(record.holders)})</span>
    </>
  );
}

/** League-wide figures for the season so far, from the league file's `overview`. */
export function OverviewPanel({ overview }: { overview: LeagueOverview }) {
  const headingId = useId();
  const { gg_runs: gg, ng_runs: ng } = overview;
  return (
    <section
      aria-labelledby={headingId}
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <h2 id={headingId} className="text-sm font-semibold text-slate-900">
        League overview
      </h2>
      <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
        <Stat label="GG matches">{leaguePct(overview.gg_pct)}%</Stat>
        <Stat label="Goals per match">{leagueGoalsPerMatch(overview.goals_per_match)}</Stat>
        <Stat label="Over 2.5 goals">{leaguePct(overview.over25_pct)}%</Stat>
        <Stat label="Home win · draw · away win">
          {wholePct(overview.home_win_pct)}% · {wholePct(overview.draw_pct)}% ·{" "}
          {wholePct(overview.away_win_pct)}%
        </Stat>
        <Stat label="Longest GG run">
          <Longest record={gg} />
        </Stat>
        <Stat label="Average GG run">{averageRun(gg?.average ?? null)}</Stat>
        <Stat label="Longest NG run">
          <Longest record={ng} />
        </Stat>
        <Stat label="Average NG run">{averageRun(ng?.average ?? null)}</Stat>
      </dl>
    </section>
  );
}
