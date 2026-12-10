/**
 * Display helpers shared by the team table and the league overview. Values stay at
 * full precision in the data and for sorting; only what is shown is rounded.
 *
 * Precision follows the size of the sample behind a number:
 * - Team figures (the table) and single matchdays rest on about 5 to 20 matches, so
 *   extra digits would only be noise: percentages are whole, goals per match 1 decimal.
 * - League figures rest on 100+ matches, and small differences matter when comparing
 *   leagues: GG % and over 2.5 % get 1 decimal, goals per match 2 decimals. Home win,
 *   draw and away win stay whole, so the three read as a quick split.
 * - Average run lengths get 1 decimal everywhere.
 */
import type { LastMatch, Run } from "./types/generated.ts";

/** Shown for a value that doesn't exist yet, such as an average over 0 matches. */
export const MISSING = "–";

/** Goals per match with one decimal: 1.5384… → "1.5". */
export function perMatch(value: number | null): string {
  return value === null ? MISSING : value.toFixed(1);
}

/** A percentage as a whole number: 38.46… → "38". */
export function wholePct(value: number | null): string {
  return value === null ? MISSING : String(Math.round(value));
}

/** A league-wide percentage (GG %, over 2.5 %) with one decimal: 50.769… → "50.8". */
export function leaguePct(value: number | null): string {
  return value === null ? MISSING : value.toFixed(1);
}

/** League goals per match with two decimals: 2.7538… → "2.75". */
export function leagueGoalsPerMatch(value: number | null): string {
  return value === null ? MISSING : value.toFixed(2);
}

/**
 * A proportion from 0 to 1 (findings.json) as a percentage with one decimal:
 * 0.8169… → "81.7". The findings rest on thousands of observations, so they follow the
 * league-figure precision.
 */
export function ratePct(value: number | null): string {
  return value === null ? MISSING : (100 * value).toFixed(1);
}

/** An average run length with one decimal: 1.913… → "1.9". */
export function averageRun(value: number | null): string {
  return value === null ? MISSING : value.toFixed(1);
}

/**
 * A run as one signed number for sorting: GG runs positive, NG runs negative.
 * Sorting high to low gives GG longest → GG 1 → NG 1 → NG longest.
 */
export function runKey(run: Run | null): number | null {
  if (run === null) return null;
  return run.kind === "GG" ? run.length : -run.length;
}

/** "vs Brentford" at home, "@ Brentford" away. */
export function opponentLabel(match: LastMatch): string {
  return `${match.venue === "home" ? "vs" : "@"} ${match.opponent}`;
}

/** The score from the team's side, with an en dash: "2–1". */
export function scoreLabel(match: LastMatch): string {
  return `${match.goals_for}–${match.goals_against}`;
}

const matchDateFormat = new Intl.DateTimeFormat("en-GB", {
  weekday: "short",
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});

/** A match date ("2026-12-02") as "Wed 2 Dec"; the raw text if it doesn't parse. */
export function matchDate(isoDate: string): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  return Number.isNaN(date.getTime()) ? isoDate : matchDateFormat.format(date);
}

const updatedFormat = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});

/** "8 Dec 2026, 22:40 UTC" for an ISO timestamp; the raw text if it doesn't parse. */
export function formatUpdated(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : `${updatedFormat.format(date)} UTC`;
}
