import { NavLink, useLocation } from "react-router";
import type { LeagueIndexEntry } from "../types/generated.ts";
import { LeagueLabel } from "./LeagueIcon.tsx";

/**
 * Links to each league's page under `basePath` (the tables at /league, the fixtures at
 * /fixtures). Navigation, not an ARIA tablist: each tab is a page with its own URL. The
 * query (the sort) is kept, so switching league keeps the view.
 */
export function LeagueTabs({
  leagues,
  basePath = "/league",
}: {
  leagues: LeagueIndexEntry[];
  basePath?: "/league" | "/fixtures";
}) {
  const { search } = useLocation();
  return (
    <nav aria-label="Leagues" className="border-b border-slate-200">
      <ul className="-mb-px flex flex-wrap gap-1">
        {leagues.map((league) => (
          <li key={league.code}>
            <NavLink
              to={{ pathname: `${basePath}/${league.code}`, search }}
              className={({ isActive }) =>
                `inline-block rounded-t-md border px-4 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-sky-600 ${
                  isActive
                    ? "border-slate-200 border-b-white bg-white text-slate-950"
                    : "border-transparent text-slate-600 hover:text-slate-950"
                }`
              }
            >
              <LeagueLabel code={league.code} name={league.name} />
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
