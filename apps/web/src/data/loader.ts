/**
 * Load the site's JSON (ADR-0005): index.json, then leagues/{code}.json on demand.
 *
 * Files come from `${BASE_URL}data/`. In development the Vite dev server serves the
 * golden fixtures there; in production the Pages deploy copies the `data` branch there
 * (ADR-0006). Full JSON Schema validation happens in the pipeline before publishing,
 * so here we check what can go wrong at the edge: the request, the JSON, the
 * schema_version and the top-level shape.
 */
import type {
  FindingsFile,
  FixturesFile,
  IndexFile,
  League,
  LeagueFile,
  MatchesFile,
  TeamStats,
} from "../types/generated.ts";

/**
 * The schema version this build understands. Typed from the generated types, so when
 * the schemas bump `schema_version` this line stops compiling until it is updated.
 */
export const SCHEMA_VERSION: NonNullable<IndexFile["schema_version"]> &
  NonNullable<LeagueFile["schema_version"]> &
  NonNullable<FindingsFile["schema_version"]> &
  NonNullable<MatchesFile["schema_version"]> &
  NonNullable<FixturesFile["schema_version"]> = 1;

/** "unpublished": the file isn't there yet (404), e.g. findings.json before its first run. */
export type DataErrorKind = "network" | "http" | "unpublished" | "parse" | "version";

export class DataError extends Error {
  readonly kind: DataErrorKind;
  readonly url: string;

  constructor(kind: DataErrorKind, url: string, message: string) {
    super(message);
    this.name = "DataError";
    this.kind = kind;
    this.url = url;
  }
}

/**
 * Where a data file lives: `data/` under the site's base path. That is
 * `/gg-tracker/data/…` on Pages, where the deploy copies the `data` branch, and in
 * development, where the dev server serves the golden fixtures at the same path.
 */
export function dataUrl(file: string, base: string = import.meta.env.BASE_URL): string {
  const prefix = base.endsWith("/") ? base : `${base}/`;
  return `${prefix}data/${file.replace(/^\/+/, "")}`;
}

type JsonObject = Record<string, unknown>;

function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

async function fetchJson(url: string, signal?: AbortSignal): Promise<JsonObject> {
  let response: Response;
  try {
    response = await fetch(url, signal ? { signal } : {});
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new DataError("network", url, `Could not reach ${url}.`);
  }
  if (!response.ok) {
    const kind = response.status === 404 ? "unpublished" : "http";
    throw new DataError(kind, url, `${url} answered ${response.status}.`);
  }
  let data: unknown;
  try {
    data = await response.json();
  } catch {
    throw new DataError("parse", url, `${url} is not valid JSON.`);
  }
  if (!isObject(data)) {
    throw new DataError("parse", url, `${url} is not a JSON object.`);
  }
  if (data.schema_version !== SCHEMA_VERSION) {
    throw new DataError(
      "version",
      url,
      `${url} has schema_version ${String(data.schema_version)}; this site reads ${SCHEMA_VERSION}.`,
    );
  }
  return data;
}

function requireArray(data: JsonObject, field: string, url: string): void {
  if (!Array.isArray(data[field])) {
    throw new DataError("parse", url, `${url} has no "${field}" list.`);
  }
}

export async function loadIndex(signal?: AbortSignal): Promise<IndexFile> {
  const url = dataUrl("index.json");
  const data = await fetchJson(url, signal);
  requireArray(data, "leagues", url);
  return data as unknown as IndexFile;
}

/** The leagues the site covers, in tab order. */
export const LEAGUE_CODES = ["E0", "SP1", "I1", "D1"] as const satisfies readonly League[];

export function isLeague(code: string | undefined): code is League {
  return (LEAGUE_CODES as readonly string[]).includes(code ?? "");
}

export type LeaguePageData = { index: IndexFile; league: LeagueFile };

/**
 * Data for a league page: the index (season, update time, tabs) and the league file,
 * fetched in parallel. An unknown code throws a 404 Response for the error view.
 */
export async function loadLeaguePage(
  code: string | undefined,
  signal?: AbortSignal,
): Promise<LeaguePageData> {
  if (!isLeague(code)) {
    throw new Response("No such league", { status: 404, statusText: "No such league" });
  }
  const [index, league] = await Promise.all([loadIndex(signal), loadLeague(code, signal)]);
  return { index, league };
}

export type TeamPageData = LeaguePageData & {
  matches: MatchesFile;
  /** The team with this slug, or null: the page shows a friendly "not found". */
  team: TeamStats | null;
  slug: string;
};

/**
 * Data for a team page: the index, the league file and matches/{code}.json, fetched in
 * parallel. Only team pages load the matches file. An unknown league code throws a 404
 * Response; an unknown team slug is not an error (team is null).
 */
export async function loadTeamPage(
  code: string | undefined,
  slug: string | undefined,
  signal?: AbortSignal,
): Promise<TeamPageData> {
  if (!isLeague(code)) {
    throw new Response("No such league", { status: 404, statusText: "No such league" });
  }
  const [index, league, matches] = await Promise.all([
    loadIndex(signal),
    loadLeague(code, signal),
    loadMatches(code, signal),
  ]);
  const team = league.teams.find((t) => t.slug != null && t.slug === slug) ?? null;
  return { index, league, matches, team, slug: slug ?? "" };
}

/** matches/{code}.json: every played match of the season, oldest first. */
export async function loadMatches(code: League, signal?: AbortSignal): Promise<MatchesFile> {
  const url = dataUrl(`matches/${code}.json`);
  const data = await fetchJson(url, signal);
  requireArray(data, "matches", url);
  return data as unknown as MatchesFile;
}

/** findings.json: does a streak make a goal "due"? Built from completed seasons. */
export async function loadFindings(signal?: AbortSignal): Promise<FindingsFile> {
  const url = dataUrl("findings.json");
  const data = await fetchJson(url, signal);
  requireArray(data, "rules", url);
  requireArray(data, "seasons", url);
  return data as unknown as FindingsFile;
}

export async function loadLeague(code: League, signal?: AbortSignal): Promise<LeagueFile> {
  const url = dataUrl(`leagues/${code}.json`);
  const data = await fetchJson(url, signal);
  requireArray(data, "teams", url);
  requireArray(data, "gg_by_matchday", url);
  return data as unknown as LeagueFile;
}

/** fixtures.json: the upcoming fixtures of the current match window (ADR-0015). */
export async function loadFixtures(signal?: AbortSignal): Promise<FixturesFile> {
  const url = dataUrl("fixtures.json");
  const data = await fetchJson(url, signal);
  requireArray(data, "competitions", url);
  return data as unknown as FixturesFile;
}

export type FixturesPageData = LeaguePageData & {
  /** null while fixtures.json isn't published yet (404): the page says so. */
  fixtures: FixturesFile | null;
};

/**
 * Data for a fixtures page: the index (tabs), the league file (the teams' stats) and
 * fixtures.json, fetched in parallel. An unknown league code throws a 404 Response. A
 * fixtures.json that isn't there yet is not an error: the pipeline publishes it from
 * step 8.3 on, so until then the page shows a friendly note.
 */
export async function loadFixturesPage(
  code: string | undefined,
  signal?: AbortSignal,
): Promise<FixturesPageData> {
  if (!isLeague(code)) {
    throw new Response("No such league", { status: 404, statusText: "No such league" });
  }
  const [index, league, fixtures] = await Promise.all([
    loadIndex(signal),
    loadLeague(code, signal),
    loadFixtures(signal).catch((error: unknown) => {
      if (error instanceof DataError && error.kind === "unpublished") return null;
      throw error;
    }),
  ]);
  return { index, league, fixtures };
}
