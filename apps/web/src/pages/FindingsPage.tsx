import { lazy, Suspense } from "react";
import { useLoaderData } from "react-router";
import {
  barSummary,
  RULE_LABELS,
  ruleRows,
  seasonSummary,
  type TableWording,
  tableRows,
  takeaway,
  verdict,
} from "../components/findings/text.ts";
import { PageTitle } from "../components/PageTitle.tsx";
import { ratePct } from "../format.ts";
import type { FindingsFile, TeamRateTable } from "../types/generated.ts";

// Recharts is most of the bundle; the charts load in their own chunk.
const charts = () => import("../components/findings/FindingsCharts.tsx");
const IntervalBarChart = lazy(() => charts().then((m) => ({ default: m.IntervalBarChart })));
const SeasonChart = lazy(() => charts().then((m) => ({ default: m.SeasonChart })));

const count = (n: number) => n.toLocaleString("en-GB");

function ChartLoading({ tall = false }: { tall?: boolean }) {
  return (
    <p className={`${tall ? "h-72" : "h-64"} text-sm text-slate-500`} aria-busy="true">
      Loading chart…
    </p>
  );
}

type TableCard = {
  key: keyof FindingsFile["team_rates"];
  title: string;
  wording: TableWording;
  labelHeader: string;
  xLabel: string;
  tooltipPrefix: string;
  note?: string;
};

const TABLES: TableCard[] = [
  {
    key: "score_after_blanks",
    title: "Teams that usually score: did they score after a blank?",
    wording: {
      subject: "teams scored",
      afterNone: "after scoring in their last match",
      streakNoun: ["blank", "blanks"],
    },
    labelHeader: "Blanks in a row",
    xLabel: "Matches in a row without scoring (0: scored last time)",
    tooltipPrefix: "Blanks in a row: ",
  },
  {
    key: "concede_after_clean_sheets",
    title: "Teams that usually concede: did they concede after a clean sheet?",
    wording: {
      subject: "teams conceded",
      afterNone: "after conceding in their last match",
      streakNoun: ["clean sheet", "clean sheets"],
      lessReason: "a team keeping clean sheets is probably defending well",
    },
    labelHeader: "Clean sheets in a row",
    xLabel: "Matches in a row without conceding (0: conceded last time)",
    tooltipPrefix: "Clean sheets in a row: ",
  },
  {
    key: "gg_after_ng_runs",
    title: "After a run of NG matches, was the next one GG?",
    wording: {
      subject: "the next match ended GG",
      afterNone: "when the team's last match was GG",
      streakNoun: ["NG match", "NG matches"],
    },
    labelHeader: "NG matches in a row",
    xLabel: "The team's NG matches in a row (0: last match was GG)",
    tooltipPrefix: "NG matches in a row: ",
    note: "Each match counts once for each team, and both share one result, so these intervals are a little narrower than they should be.",
  },
];

function TeamRateCard({ card, table }: { card: TableCard; table: TeamRateTable }) {
  const rows = tableRows(table);
  return (
    <article className="flex flex-col rounded-lg border border-slate-200 bg-white p-4">
      <h3 className="font-semibold text-slate-900">{card.title}</h3>
      <p className="mt-1 text-xs text-slate-500">
        {table.condition}. Hit: {table.outcome}.
      </p>
      <p className="mt-3 text-sm text-slate-800">{takeaway(table, card.wording)}</p>
      <div className="mt-3">
        <Suspense fallback={<ChartLoading />}>
          <IntervalBarChart
            rows={rows}
            summary={barSummary(card.title, rows, table.overall.rate ?? undefined)}
            caption={card.title}
            labelHeader={card.labelHeader}
            tooltipPrefix={card.tooltipPrefix}
            reference={table.overall.rate ?? undefined}
            xLabel={card.xLabel}
          />
        </Suspense>
      </div>
      {card.note && <p className="mt-2 text-xs text-slate-500">{card.note}</p>}
    </article>
  );
}

/** "Is a goal ever due?": the backtest findings over completed seasons, in plain words. */
export function FindingsPage() {
  const findings = useLoaderData<FindingsFile>();
  const { seasons, leagues, rules, team_rates: rates } = findings;
  const byId = new Map(rules.map((r) => [r.id, r]));
  const baseline = byId.get("baseline");
  const averages = byId.get("season_averages");
  const blank = byId.get("after_a_blank");
  const { due, averages: averagesHelp } = verdict(findings);
  const span = `${seasons[0]} to ${seasons.at(-1)}`;
  const leagueNames = leagues.map((l) => l.name);
  const leagueList = `${leagueNames.slice(0, -1).join(", ")} and ${leagueNames.at(-1)}`;
  const smallest = Object.values(rates)
    .flatMap((t) => t.buckets)
    .reduce((a, b) => (b.n < a.n ? b : a));
  const rows = ruleRows(rules);

  return (
    <article className="mx-auto max-w-5xl space-y-10">
      <PageTitle
        parts={['Is a goal ever "due"?']}
        description="Sixteen seasons of the top four leagues tested: a team going without a goal is not more likely to score next time, while season averages carry some signal."
      />
      <header className="space-y-3">
        <h1 className="text-3xl font-semibold">Is a goal ever &quot;due&quot;?</h1>
        <p className="max-w-3xl text-slate-700">
          You often hear that a team that hasn&apos;t scored for a while is &quot;due&quot; a goal.
          We checked that idea against {seasons.length} completed seasons ({span}) of the{" "}
          {leagueList}: {baseline ? count(baseline.overall.eligible) : "–"} matches where both teams
          had already played at least {findings.method.min_matches_played} games that season. Each
          match is judged only on what had happened before it.
        </p>
        <div className="max-w-3xl rounded-lg border border-slate-300 bg-white p-4">
          <p className="font-semibold text-slate-900">
            {due
              ? "Short answer: not clearly. One pattern below points the “due” way. Read it as a past pattern, not a prediction."
              : "Short answer: no. A team's recent blanks, clean sheets or NG runs made no useful difference to what happened next."}
          </p>
          <p className="mt-1 text-sm text-slate-700">
            {averagesHelp
              ? "Season averages did carry some signal, as the rule comparison below shows."
              : "Season averages didn't clearly beat the baseline either."}
          </p>
        </div>
      </header>

      <section aria-labelledby="team-level" className="space-y-4">
        <h2 id="team-level" className="text-xl font-semibold">
          Team by team: what happened after a streak
        </h2>
        <p className="max-w-3xl text-sm text-slate-700">
          For every team in every match, we looked at its streak going in and what it did next. If
          streaks made a goal &quot;due&quot;, the bars further right would be taller.
        </p>
        <div className="grid gap-4 lg:grid-cols-3">
          {TABLES.map((card) => (
            <TeamRateCard key={card.key} card={card} table={rates[card.key]} />
          ))}
        </div>
      </section>

      <section aria-labelledby="rules" className="space-y-4">
        <h2 id="rules" className="text-xl font-semibold">
          Picking matches: blanks against season averages
        </h2>
        {baseline && averages && blank && (
          <p className="max-w-3xl text-sm text-slate-700">
            Every eligible match ended GG {ratePct(baseline.overall.rate)}% of the time. Picking
            only matches where {averages.name.charAt(0).toLowerCase()}
            {averages.name.slice(1)} gave {ratePct(averages.overall.rate)}% (
            {count(averages.overall.selected)} matches). Picking matches where{" "}
            {blank.name.charAt(0).toLowerCase()}
            {blank.name.slice(1)} gave {ratePct(blank.overall.rate)}% (
            {count(blank.overall.selected)} matches).
          </p>
        )}
        <div className="max-w-3xl rounded-lg border border-slate-200 bg-white p-4">
          <Suspense fallback={<ChartLoading />}>
            <IntervalBarChart
              rows={rows}
              summary={barSummary("GG rate of the matches each rule picked", rows)}
              caption="GG rate of the matches each rule picked"
              labelHeader="Rule"
              tooltipPrefix=""
            />
          </Suspense>
        </div>
      </section>

      <section aria-labelledby="seasons" className="space-y-4">
        <h2 id="seasons" className="text-xl font-semibold">
          Season by season
        </h2>
        <p className="max-w-3xl text-sm text-slate-700">{seasonSummary(rules, seasons)}</p>
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <Suspense fallback={<ChartLoading tall />}>
            <SeasonChart rules={rules} summary={seasonSummary(rules, seasons)} />
          </Suspense>
        </div>
      </section>

      <section aria-labelledby="limits" className="max-w-3xl space-y-3">
        <h2 id="limits" className="text-xl font-semibold">
          What this can&apos;t tell you
        </h2>
        <ul className="list-disc space-y-2 pl-5 text-sm text-slate-700">
          <li>
            <strong>Whether you would make money.</strong> We have no odds data. Bookmakers&apos;
            prices already reflect things like season averages, so a higher hit rate is not a
            profit.
          </li>
          <li>
            <strong>Scores or margins.</strong> Only whether teams scored, conceded, or both scored.
          </li>
          <li>
            <strong>The future.</strong> These are past seasons of four leagues. Other leagues and
            future seasons can differ.
          </li>
          <li>
            <strong>Much about small groups.</strong> The smallest group here has only{" "}
            {count(smallest.n)} observations; its interval is wide.
          </li>
          <li>
            <strong>Independent results.</strong> Each team in a match is one observation, and a
            team&apos;s matches within a season are related, so the intervals are a guide, not an
            exact measure.
          </li>
        </ul>
        <p className="text-xs text-slate-500">
          Rules compared: {Object.values(RULE_LABELS).join(", ")}. Method:{" "}
          <a
            className="underline"
            href="https://github.com/PsyrrasG/gg-tracker/blob/main/docs/adr/0004-backtest-methodology.md"
          >
            backtest methodology
          </a>{" "}
          and{" "}
          <a
            className="underline"
            href="https://github.com/PsyrrasG/gg-tracker/blob/main/docs/adr/0008-findings.md"
          >
            findings
          </a>
          .
        </p>
      </section>

      <aside className="max-w-3xl rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-slate-800">
        <h2 className="font-semibold">Responsible gambling</h2>
        <p className="mt-1">
          This page is descriptive statistics, not betting advice. Past results, streaks and runs do
          not tell you what will happen next. If you bet, only stake what you can afford to lose.
          For free, confidential help, visit{" "}
          <a className="underline" href="https://www.begambleaware.org/">
            BeGambleAware
          </a>
          .
        </p>
      </aside>
    </article>
  );
}
