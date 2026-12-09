/**
 * Load the site's JSON (ADR-0005): index.json, then leagues/{code}.json on demand.
 *
 * Files come from `${BASE_URL}data/`. In development the Vite dev server serves the
 * golden fixtures there; in production the Pages deploy copies the `data` branch there
 * (ADR-0006). Full JSON Schema validation happens in the pipeline before publishing,
 * so here we check what can go wrong at the edge: the request, the JSON, the
 * schema_version and the top-level shape.
 */
import type { IndexFile, League, LeagueFile } from "../types/generated.ts";

/**
 * The schema version this build understands. Typed from the generated types, so when
 * the schemas bump `schema_version` this line stops compiling until it is updated.
 */
export const SCHEMA_VERSION: NonNullable<IndexFile["schema_version"]> &
  NonNullable<LeagueFile["schema_version"]> = 1;

export type DataErrorKind = "network" | "http" | "parse" | "version";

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
    throw new DataError("http", url, `${url} answered ${response.status}.`);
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

export async function loadLeague(code: League, signal?: AbortSignal): Promise<LeagueFile> {
  const url = dataUrl(`leagues/${code}.json`);
  const data = await fetchJson(url, signal);
  requireArray(data, "teams", url);
  requireArray(data, "gg_by_matchday", url);
  return data as unknown as LeagueFile;
}
