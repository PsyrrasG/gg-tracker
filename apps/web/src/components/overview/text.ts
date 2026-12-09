/**
 * Plain-text pieces of the league overview: run holders, the chart summary read by
 * screen readers, and the matchday tooltip. Pure, so they're easy to test.
 */
import { leaguePct, wholePct } from "../../format.ts";
import type { MatchdayStats } from "../../types/generated.ts";

/** How many tied teams to name before "+N more". */
export const MAX_HOLDERS = 3;

/** "Fulham, Ipswich", or the first three and "+5 more". */
export function holdersLabel(holders: readonly string[], max = MAX_HOLDERS): string {
  const shown = holders.slice(0, max).join(", ");
  const rest = holders.length - max;
  return rest > 0 ? `${shown} +${rest} more` : shown;
}

/** "matchday 4", "matchdays 4 and 9", "matchdays 4, 9 and 11", or "5 matchdays". */
export function matchdayList(numbers: readonly number[]): string {
  if (numbers.length === 1) return `matchday ${numbers[0]}`;
  if (numbers.length > 3) return `${numbers.length} matchdays`;
  const last = numbers.at(-1);
  return `matchdays ${numbers.slice(0, -1).join(", ")} and ${last}`;
}

/** The matchdays where `gg_pct` equals the extreme value. */
function extreme(days: readonly MatchdayStats[], pick: (a: number, b: number) => number) {
  // Wrapped: reduce would also pass the index and array to Math.min / Math.max.
  const value = days.map((d) => d.gg_pct).reduce((a, b) => pick(a, b));
  return { value, matchdays: days.filter((d) => d.gg_pct === value).map((d) => d.matchday) };
}

/**
 * What the chart shows, in one or two sentences: the number of matchdays, the
 * lowest and highest GG %, the season average and any incomplete matchdays.
 */
export function chartSummary(days: readonly MatchdayStats[], seasonPct: number): string {
  if (days.length === 0) return "GG % by matchday: no matches have been played yet.";
  const low = extreme(days, Math.min);
  const high = extreme(days, Math.max);
  const count = days.length === 1 ? "1 matchday" : `${days.length} matchdays`;
  const parts = [
    `GG % by matchday, ${count}:`,
    `lowest ${wholePct(low.value)}% (${matchdayList(low.matchdays)}),`,
    `highest ${wholePct(high.value)}% (${matchdayList(high.matchdays)}),`,
    `season average ${leaguePct(seasonPct)}%.`,
  ];
  const open = days.filter((d) => !d.complete).map((d) => d.matchday);
  if (open.length === 1) {
    parts.push(`Matchday ${open[0]} is not complete yet.`);
  } else if (open.length > 1) {
    const list = matchdayList(open);
    parts.push(`${list.charAt(0).toUpperCase()}${list.slice(1)} are not complete yet.`);
  }
  return parts.join(" ");
}

/** "Matchday 14: 80% GG (8 of 10 matches)", plus a line when it's not complete. */
export function tooltipLines(day: MatchdayStats): string[] {
  const noun = day.matches === 1 ? "match" : "matches";
  const lines = [
    `Matchday ${day.matchday}: ${wholePct(day.gg_pct)}% GG (${day.gg} of ${day.matches} ${noun})`,
  ];
  if (!day.complete) {
    lines.push(`Not complete: ${day.teams_done} of ${day.teams} teams have played it`);
  }
  return lines;
}
