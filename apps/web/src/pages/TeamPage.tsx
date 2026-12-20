import { Link, useLoaderData } from "react-router";
import { LeagueIcon, LeagueLabel } from "../components/LeagueIcon.tsx";
import { PageTitle } from "../components/PageTitle.tsx";
import { FiguresTable } from "../components/team-page/FiguresTable.tsx";
import { ResultsTable } from "../components/team-page/ResultsTable.tsx";
import { teamResults } from "../components/team-page/results.ts";
import type { TeamPageData } from "../data/loader.ts";
import { formatUpdated } from "../format.ts";

const linkClass =
  "underline underline-offset-2 hover:text-slate-950 focus-visible:rounded-sm focus-visible:outline-2 focus-visible:outline-sky-600";

/** One team's season: all/home/away figures and every result, newest first. */
export function TeamPage() {
  const { index, league, matches, team, slug } = useLoaderData<TeamPageData>();
  const code = league.league.code;
  const leagueName = league.league.name;
  const back = (
    <Link
      to={`/league/${code}`}
      className={`inline-flex items-center gap-1.5 text-sm text-slate-600 ${linkClass}`}
    >
      <span aria-hidden="true">←</span>
      <LeagueIcon code={code} />
      {leagueName} Table
    </Link>
  );

  if (team === null) {
    return (
      <section className="space-y-4">
        <PageTitle parts={["Team Not Found", leagueName]} />
        {back}
        <div className="max-w-2xl rounded-lg border border-slate-200 bg-white p-6">
          <h1 className="text-xl font-semibold">Team Not Found</h1>
          <p className="mt-2 text-slate-700">
            There&apos;s no team at &ldquo;{slug}&rdquo; in the {leagueName} {league.season}. It may
            have been renamed, or the link may be mistyped.
          </p>
          <p className="mt-4">
            <Link to={`/league/${code}`} className={linkClass}>
              See Every {leagueName} Team
            </Link>
          </p>
        </div>
      </section>
    );
  }

  const results = teamResults(matches.matches, team.slug ?? slug);
  return (
    <section className="mx-auto max-w-4xl space-y-6">
      <PageTitle
        parts={[team.team, leagueName]}
        description={`${team.team} in the ${leagueName} ${league.season}: GG/NG, goals for and against, home and away, and every result so far. Descriptive statistics, not betting advice.`}
      />
      <div className="space-y-2">
        {back}
        <h1 className="text-2xl font-semibold">{team.team}</h1>
        <p className="text-sm text-slate-600">
          <LeagueLabel code={code} name={leagueName} /> {league.season} · {team.all.matches} matches
          · data updated {formatUpdated(index.generated_at)}
        </p>
      </div>

      <section aria-labelledby="figures" className="space-y-2">
        <h2 id="figures" className="text-lg font-semibold">
          This Season
        </h2>
        <FiguresTable team={team} />
      </section>

      <section aria-labelledby="results" className="space-y-2">
        <h2 id="results" className="text-lg font-semibold">
          Results
        </h2>
        <ResultsTable
          teamName={team.team}
          league={code}
          leagueName={leagueName}
          season={league.season}
          results={results}
        />
      </section>

      <p className="max-w-3xl rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-700">
        GG means both teams scored. Current runs and the &quot;in a row without&quot; counts
        describe what has already happened. They don&apos;t make a goal &quot;due&quot;:{" "}
        <Link to="/findings" className={linkClass}>
          we checked every completed season since 2010-11
        </Link>{" "}
        and a team&apos;s recent blanks made no useful difference to what came next.
      </p>
    </section>
  );
}
