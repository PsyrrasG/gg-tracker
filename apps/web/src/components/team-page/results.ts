/** A team's season results from matches/{code}.json, seen from the team's side. */
import type { MatchRecord, MatchSide, Outcome, Venue } from "../../types/generated.ts";

export type TeamResult = {
  date: string;
  kickoff: string | null;
  matchday: number;
  venue: Venue;
  opponent: MatchSide;
  goalsFor: number;
  goalsAgainst: number;
  outcome: Outcome;
};

/** The team's matches, newest first. The file is oldest first (date, then kickoff). */
export function teamResults(matches: readonly MatchRecord[], slug: string): TeamResult[] {
  const results: TeamResult[] = [];
  for (const m of matches) {
    const home = m.home.slug === slug;
    if (!home && m.away.slug !== slug) continue;
    results.push({
      date: m.date,
      kickoff: m.kickoff,
      matchday: m.matchday,
      venue: home ? "home" : "away",
      opponent: home ? m.away : m.home,
      goalsFor: home ? m.home_goals : m.away_goals,
      goalsAgainst: home ? m.away_goals : m.home_goals,
      outcome: m.is_gg ? "GG" : "NG",
    });
  }
  return results.reverse();
}
