import { createContext, useContext } from "react";
import { Link } from "react-router";
import type { League, TeamStats } from "../../types/generated.ts";

/**
 * The league whose team pages the table links to. Without one (or without a slug in
 * older data), team names are plain text, so the table also works outside a router.
 */
export const TeamLinkLeague = createContext<League | null>(null);

/** A team's name, linked to its team page when there's somewhere to link to. */
export function TeamName({ team }: { team: Pick<TeamStats, "team" | "slug"> }) {
  const league = useContext(TeamLinkLeague);
  if (league === null || !team.slug) return <>{team.team}</>;
  return (
    <Link
      to={`/league/${league}/team/${team.slug}`}
      className="underline decoration-slate-300 underline-offset-2 hover:decoration-slate-900 focus-visible:rounded-sm focus-visible:outline-2 focus-visible:outline-sky-600"
    >
      {team.team}
    </Link>
  );
}
