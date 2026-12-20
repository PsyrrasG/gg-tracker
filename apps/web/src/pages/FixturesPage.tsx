import { useLoaderData } from "react-router";
import { FixtureCards } from "../components/fixtures/FixtureCards.tsx";
import { FixturesTable } from "../components/fixtures/FixturesTable.tsx";
import { LeagueIcon } from "../components/LeagueIcon.tsx";
import { LeagueTabs } from "../components/LeagueTabs.tsx";
import { PageTitle } from "../components/PageTitle.tsx";
import {
  competitionFor,
  groupByLocalDate,
  joinFixtures,
  localTimeZone,
  visibleFixtures,
  windowLabel,
} from "../data/fixtures.ts";
import type { FixturesPageData } from "../data/loader.ts";
import { formatUpdated } from "../format.ts";

/** A note box for the empty states: information, not an error. */
function Note({ children }: { children: React.ReactNode }) {
  return (
    <p className="max-w-3xl rounded-lg border border-slate-200 bg-white p-6 text-slate-700">
      {children}
    </p>
  );
}

/**
 * #/fixtures/:code: this window's fixtures for one league, each with both teams' season
 * figures from leagues/{code}.json. Descriptive only: the figures are what has happened.
 * Times and dates are in the visitor's time zone; fixtures that kicked off more than
 * three hours ago are hidden.
 */
export function FixturesPage() {
  const { index, league, fixtures } = useLoaderData<FixturesPageData>();
  const name = league.league.name;

  const header = (
    <>
      <PageTitle
        parts={[`${name} Fixtures`]}
        description={`This window's ${name} fixtures with both teams' GG/NG, goals and recent results. Descriptive statistics, not betting advice.`}
      />
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <LeagueIcon code={league.league.code} size="lg" />
        <span>
          {name} Fixtures <span className="text-slate-500">{league.season}</span>
        </span>
      </h1>
    </>
  );

  if (fixtures === null) {
    return (
      <section className="space-y-4">
        {header}
        <LeagueTabs leagues={index.leagues} basePath="/fixtures" />
        <Note>No fixtures published yet. They appear here after a scheduled data update.</Note>
      </section>
    );
  }

  const listed = competitionFor(fixtures, league.league.code)?.fixtures ?? [];
  const rows = visibleFixtures(joinFixtures(listed, league), new Date());
  const groups = groupByLocalDate(rows);
  const window = windowLabel(fixtures.window);

  return (
    <section className="space-y-4">
      {header}
      <div className="space-y-1 text-sm text-slate-600">
        <p>
          {window.charAt(0).toUpperCase()}
          {window.slice(1)} · kick-off times in your time zone ({localTimeZone()})
        </p>
        <p>
          Fixtures updated {formatUpdated(fixtures.generated_at)} · team figures updated{" "}
          {formatUpdated(index.generated_at)}
        </p>
      </div>
      <LeagueTabs leagues={index.leagues} basePath="/fixtures" />
      {rows.length === 0 ? (
        <Note>
          {listed.length === 0 ? "No" : "No more"} {name} fixtures in this window: {window}.
        </Note>
      ) : (
        <>
          <div className="hidden xl:block">
            <FixturesTable
              groups={groups}
              caption={`${name} fixtures, ${window}. Each row shows the home team's figures, the fixture, then the away team's figures in mirror order.`}
            />
          </div>
          <div className="xl:hidden">
            <FixtureCards groups={groups} />
          </div>
        </>
      )}
      <div className="max-w-3xl space-y-2 text-sm text-slate-600">
        <p>
          For and Against are goals per match this season, Run is the current GG/NG run and Last 5
          the latest five results. The arrow in each Last 5 header points at the newest result; in
          the table, that's the one nearest the fixture. In the table, hover over, tap or focus a
          fixture to see its kick-off time. These describe matches already played, not what will
          happen in this one. Our backtest found that streaks don&apos;t predict the next result;
          season averages carry more signal.
        </p>
        <p>{fixtures.source?.freshness}</p>
      </div>
    </section>
  );
}
