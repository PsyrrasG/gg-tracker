/**
 * Weekly reports (ADR-0013): `reports/<year>-W<week>.md` on main, bundled at build time.
 *
 * A report reaches main only when the owner merges its pull request, after the grounding
 * check. The build turns each file into its own lazy chunk (`import.meta.glob`), so the
 * list needs only the file names and a report's text loads when it's opened. A merged
 * report changes `reports/**`, which redeploys the site (pages.yml).
 *
 * Outside production the grounding check's fixture report is listed as 2026-W50: tests
 * and the e2e build (`--mode e2e`) see only the fixture, the dev server sees it with the
 * published reports. Production builds never include it.
 *
 * The text is written by an AI agent: render it only with ReportMarkdown (no raw HTML).
 */

import type { LeagueIndexEntry } from "../types/generated.ts";
import { loadIndex } from "./loader.ts";

/** Loads one report's Markdown, by week. */
export type ReportSources = Record<string, () => Promise<string>>;

export interface ReportEntry {
  /** "2026-W50" */
  week: string;
  year: number;
  number: number;
}

const WEEK = /^(\d{4})-W(\d{2})$/;
const FILE = /(?:^|\/)(\d{4}-W\d{2})\.md$/;

function fromFiles(files: Record<string, () => Promise<string>>): ReportSources {
  const sources: ReportSources = {};
  for (const [file, load] of Object.entries(files)) {
    const week = FILE.exec(file)?.[1];
    if (week) sources[week] = load;
  }
  return sources;
}

const published = fromFiles(
  import.meta.glob<string>("../../../../reports/*.md", { query: "?raw", import: "default" }),
);

const fixture: ReportSources =
  import.meta.env.DEV || import.meta.env.MODE === "e2e"
    ? {
        "2026-W50": () =>
          import("../../../../scripts/tests/fixtures/weekly/report.md?raw").then((m) => m.default),
      }
    : {};

/**
 * The reports the site shows.
 * - production: the published reports only;
 * - tests and the e2e build: the fixture only, so they don't depend on which reports
 *   have been published (a real 2026-W50 once replaced the fixture and broke them);
 * - the dev server: both, a published report winning over the fixture for its week.
 */
const mode = import.meta.env.MODE;
export const REPORTS: ReportSources =
  mode === "test" || mode === "e2e" ? fixture : { ...fixture, ...published };

/** "2026-W50" → { year: 2026, number: 50 }, or null for anything else. */
export function parseWeek(week: string): ReportEntry | null {
  const match = WEEK.exec(week);
  if (!match) return null;
  const year = Number(match[1]);
  const number = Number(match[2]);
  if (number < 1 || number > weeksInYear(year)) return null;
  return { week, year, number };
}

/** ISO years have 52 weeks, or 53 when 28 December falls in week 53. */
function weeksInYear(year: number): number {
  return isoWeekOf(new Date(Date.UTC(year, 11, 28)));
}

function isoWeekOf(date: Date): number {
  const thursday = new Date(date);
  thursday.setUTCDate(date.getUTCDate() + 3 - ((date.getUTCDay() + 6) % 7));
  const firstThursday = new Date(Date.UTC(thursday.getUTCFullYear(), 0, 4));
  return 1 + Math.round((thursday.getTime() - firstThursday.getTime()) / (7 * 86_400_000));
}

/** Monday of an ISO week, in UTC. */
export function weekStart(entry: ReportEntry): Date {
  const jan4 = new Date(Date.UTC(entry.year, 0, 4));
  const monday = new Date(jan4);
  monday.setUTCDate(jan4.getUTCDate() - ((jan4.getUTCDay() + 6) % 7) + (entry.number - 1) * 7);
  return monday;
}

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
const DAY_YEAR = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

/** "Week 50, 2026" */
export function weekLabel(entry: ReportEntry): string {
  return `Week ${entry.number}, ${entry.year}`;
}

/** "7 Dec – 13 Dec 2026": the Monday to Sunday the report's week covers. */
export function weekRange(entry: ReportEntry): string {
  const start = weekStart(entry);
  const end = new Date(start);
  end.setUTCDate(start.getUTCDate() + 6);
  return `${DAY.format(start)} – ${DAY_YEAR.format(end)}`;
}

/** Every report, newest first. */
export function listReports(sources: ReportSources = REPORTS): ReportEntry[] {
  return Object.keys(sources)
    .map(parseWeek)
    .filter((entry): entry is ReportEntry => entry !== null)
    .sort((a, b) => b.week.localeCompare(a.week));
}

/** One report's Markdown, or null if there's no report for that week. */
export async function loadReport(
  week: string | undefined,
  sources: ReportSources = REPORTS,
): Promise<{ entry: ReportEntry; markdown: string } | null> {
  const entry = week ? parseWeek(week) : null;
  const load = entry ? sources[entry.week] : undefined;
  if (!entry || !load) return null;
  return { entry, markdown: await load() };
}

export type ReportPageData = {
  /** null: there's no report for that week. */
  report: Awaited<ReturnType<typeof loadReport>>;
  leagues: LeagueIndexEntry[];
};

/**
 * Data for a report page: the report, and index.json's leagues for the flags. The flags
 * are decoration, so a report still shows when index.json can't be loaded.
 */
export async function loadReportPage(
  week: string | undefined,
  signal?: AbortSignal,
): Promise<ReportPageData> {
  const [report, leagues] = await Promise.all([
    loadReport(week),
    loadIndex(signal).then(
      (index) => index.leagues,
      () => [],
    ),
  ]);
  return { report, leagues };
}
