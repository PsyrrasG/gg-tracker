import type { SortingState } from "@tanstack/react-table";
import { lazy, Suspense, useEffect } from "react";
import { useLoaderData, useSearchParams } from "react-router";
import { LeagueIcon } from "../components/LeagueIcon.tsx";
import { LeagueTabs } from "../components/LeagueTabs.tsx";
import { ChartPlaceholder } from "../components/overview/ChartPlaceholder.tsx";
import { OverviewPanel } from "../components/overview/OverviewPanel.tsx";
import { PageTitle } from "../components/PageTitle.tsx";
import { SORTABLE_IDS } from "../components/team-table/columns.tsx";
import { isDefaultSort, parseSort, sortToSearch } from "../components/team-table/sorting.ts";
import { TeamTable } from "../components/team-table/TeamTable.tsx";
import { ViewSwitch } from "../components/team-table/ViewSwitch.tsx";
import { parseView, type TableView, viewToSearch } from "../components/team-table/view.ts";
import type { LeaguePageData } from "../data/loader.ts";
import { formatUpdated } from "../format.ts";

// Recharts is most of the bundle; load it in its own chunk so the table doesn't wait.
const MatchdayChart = lazy(() =>
  import("../components/overview/MatchdayChart.tsx").then((m) => ({ default: m.MatchdayChart })),
);

/** A league's team table; the sort and the shown groups are in the URL (?sort=…&dir=…&view=…). */
export function LeaguePage() {
  const { index, league } = useLoaderData<LeaguePageData>();
  const [searchParams, setSearchParams] = useSearchParams();
  const sorting = parseSort(searchParams, SORTABLE_IDS);
  const view = parseView(searchParams);
  // Data published before points were added has none, and the table falls back to A→Z.
  const hasPoints = league.teams.some((team) => team.all.points != null);

  // Drop sort and view params the table doesn't understand, so the URL matches what's shown.
  useEffect(() => {
    const cleaned = viewToSearch(view, sortToSearch(sorting, searchParams));
    if (cleaned.toString() !== searchParams.toString()) {
      setSearchParams(cleaned, { replace: true });
    }
  }, [sorting, view, searchParams, setSearchParams]);

  const onSortingChange = (next: SortingState) => {
    setSearchParams(sortToSearch(next, searchParams), { replace: true });
  };

  const onViewChange = (next: TableView) => {
    setSearchParams(viewToSearch(next, searchParams), { replace: true });
  };

  return (
    <section className="space-y-4">
      <PageTitle
        parts={[league.league.name, "League Tables"]}
        description={`${league.league.name} ${league.season}: GG/NG rates, goals, over 2.5, runs and recent results for every team. Descriptive statistics, not betting advice.`}
      />
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-semibold">
          <LeagueIcon code={league.league.code} size="lg" />
          <span>
            {league.league.name} Table <span className="text-slate-500">{league.season}</span>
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
      <ViewSwitch view={view} onChange={onViewChange} />
      <TeamTable
        leagueName={league.league.name}
        leagueCode={league.league.code}
        teams={league.teams}
        view={view}
        sorting={sorting}
        onSortingChange={onSortingChange}
      />
      {hasPoints && (
        <p className="max-w-3xl text-sm text-slate-600">
          {isDefaultSort(sorting) && "Sorted by points, then goal difference and goals scored. "}
          Official tables may differ (head-to-head tie-breaks, point deductions).
        </p>
      )}
      <p className="max-w-3xl text-sm text-slate-600">
        GG means both teams scored. Current runs and the &quot;in a row without&quot; counts
        describe what has already happened. Our backtest found that a team going without a goal does
        not make one more likely next time, so they are not predictions. Season averages carry more
        signal than streaks.
      </p>
    </section>
  );
}
