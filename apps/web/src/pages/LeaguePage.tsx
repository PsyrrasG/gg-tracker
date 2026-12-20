import type { SortingState } from "@tanstack/react-table";
import { lazy, Suspense, useEffect } from "react";
import { useLoaderData, useSearchParams } from "react-router";
import { LeagueIcon } from "../components/LeagueIcon.tsx";
import { LeagueTabs } from "../components/LeagueTabs.tsx";
import { ChartPlaceholder } from "../components/overview/ChartPlaceholder.tsx";
import { OverviewPanel } from "../components/overview/OverviewPanel.tsx";
import { PageTitle } from "../components/PageTitle.tsx";
import { SORTABLE_IDS } from "../components/team-table/columns.tsx";
import { parseSort, sortToSearch } from "../components/team-table/sorting.ts";
import { TeamTable } from "../components/team-table/TeamTable.tsx";
import type { LeaguePageData } from "../data/loader.ts";
import { formatUpdated } from "../format.ts";

// Recharts is most of the bundle; load it in its own chunk so the table doesn't wait.
const MatchdayChart = lazy(() =>
  import("../components/overview/MatchdayChart.tsx").then((m) => ({ default: m.MatchdayChart })),
);

/** A league's team table, with the sort kept in the URL (?sort=…&dir=…). */
export function LeaguePage() {
  const { index, league } = useLoaderData<LeaguePageData>();
  const [searchParams, setSearchParams] = useSearchParams();
  const sorting = parseSort(searchParams, SORTABLE_IDS);

  // Drop sort params the table doesn't understand, so the URL matches what's shown.
  useEffect(() => {
    const cleaned = sortToSearch(sorting, searchParams);
    if (cleaned.toString() !== searchParams.toString()) {
      setSearchParams(cleaned, { replace: true });
    }
  }, [sorting, searchParams, setSearchParams]);

  const onSortingChange = (next: SortingState) => {
    setSearchParams(sortToSearch(next, searchParams), { replace: true });
  };

  return (
    <section className="space-y-4">
      <PageTitle
        parts={[`${league.league.name} GG/NG Stats`]}
        description={`${league.league.name} ${league.season}: GG/NG rates, goals, over 2.5, runs and recent results for every team. Descriptive statistics, not betting advice.`}
      />
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-semibold">
          <LeagueIcon code={league.league.code} size="lg" />
          <span>
            {league.league.name} <span className="text-slate-500">{league.season}</span>
          </span>
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Data updated {formatUpdated(index.generated_at)} · {league.overview.matches} matches, last
          on {league.overview.last_date}
        </p>
      </div>
      <LeagueTabs leagues={index.leagues} />
      <div className="grid gap-4 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <OverviewPanel overview={league.overview} />
        <Suspense fallback={<ChartPlaceholder />}>
          {/* Keyed by league: a fresh chart, so no tooltip carries over between leagues. */}
          <MatchdayChart
            key={league.league.code}
            days={league.gg_by_matchday}
            seasonPct={league.overview.gg_pct}
          />
        </Suspense>
      </div>
      <TeamTable
        leagueName={league.league.name}
        leagueCode={league.league.code}
        teams={league.teams}
        sorting={sorting}
        onSortingChange={onSortingChange}
      />
      <p className="max-w-3xl text-sm text-slate-600">
        GG means both teams scored. Current runs and the &quot;in a row without&quot; counts
        describe what has already happened. Our backtest found that a team going without a goal does
        not make one more likely next time, so they are not predictions. Season averages carry more
        signal than streaks.
      </p>
    </section>
  );
}
