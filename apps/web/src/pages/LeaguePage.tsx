import type { SortingState } from "@tanstack/react-table";
import { useEffect } from "react";
import { useLoaderData, useSearchParams } from "react-router";
import { LeagueTabs } from "../components/LeagueTabs.tsx";
import { SORTABLE_IDS } from "../components/team-table/columns.tsx";
import { formatUpdated } from "../components/team-table/format.ts";
import { parseSort, sortToSearch } from "../components/team-table/sorting.ts";
import { TeamTable } from "../components/team-table/TeamTable.tsx";
import type { LeaguePageData } from "../data/loader.ts";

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
      <div>
        <h1 className="text-2xl font-semibold">
          {league.league.name} <span className="text-slate-500">{league.season}</span>
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Data updated {formatUpdated(index.generated_at)} · {league.overview.matches} matches, last
          on {league.overview.last_date}
        </p>
      </div>
      <LeagueTabs leagues={index.leagues} />
      <TeamTable
        leagueName={league.league.name}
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
