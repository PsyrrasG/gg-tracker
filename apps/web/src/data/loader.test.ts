import { describe, expect, it, vi } from "vitest";
import { golden, stubFetch, stubGoldenFetch } from "../test-utils.ts";
import {
  DataError,
  dataUrl,
  loadFindings,
  loadFixtures,
  loadFixturesPage,
  loadIndex,
  loadLeague,
  loadMatches,
  loadTeamPage,
  SCHEMA_VERSION,
} from "./loader.ts";

async function failure(promise: Promise<unknown>): Promise<DataError> {
  const error: unknown = await promise.then(
    () => undefined,
    (e: unknown) => e,
  );
  expect(error).toBeInstanceOf(DataError);
  return error as DataError;
}

describe("dataUrl", () => {
  it.each([
    ["/gg-tracker/", "index.json", "/gg-tracker/data/index.json"],
    ["/gg-tracker/", "leagues/E0.json", "/gg-tracker/data/leagues/E0.json"],
    ["/gg-tracker", "index.json", "/gg-tracker/data/index.json"],
    ["/", "index.json", "/data/index.json"],
    ["./", "leagues/D1.json", "./data/leagues/D1.json"],
    ["/gg-tracker/", "/index.json", "/gg-tracker/data/index.json"],
  ])("base %s + %s -> %s", (base, file, expected) => {
    expect(dataUrl(file, base)).toBe(expected);
  });

  it("uses the site's base path by default", () => {
    expect(dataUrl("index.json")).toBe(`${import.meta.env.BASE_URL}data/index.json`);
  });

  it("fetches under /gg-tracker/data/ when built for Pages", async () => {
    vi.stubEnv("BASE_URL", "/gg-tracker/");
    const fetchMock = stubFetch(golden("index.json"));
    await loadIndex();
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/gg-tracker/data/index.json");
  });
});

describe("loadIndex", () => {
  it("loads the golden index from the data folder", async () => {
    const fetchMock = stubFetch(golden("index.json"));
    const index = await loadIndex();
    // BASE_URL is "/" under Vitest; vite.config.test.ts pins the real base path.
    expect(fetchMock).toHaveBeenCalledWith(`${import.meta.env.BASE_URL}data/index.json`, {});
    expect(dataUrl("index.json")).toMatch(/\/data\/index\.json$/);
    expect(index.schema_version).toBe(SCHEMA_VERSION);
    expect(index.leagues.map((l) => l.code)).toEqual(["E0", "SP1", "I1", "D1"]);
  });

  it("reports a missing file as unpublished", async () => {
    stubFetch("Not found", 404);
    const error = await failure(loadIndex());
    expect(error.kind).toBe("unpublished");
    expect(error.message).toContain("404");
  });

  it("reports other HTTP failures as http errors", async () => {
    stubFetch("Server error", 503);
    expect((await failure(loadIndex())).kind).toBe("http");
  });

  it("reports bad JSON as a parse error", async () => {
    stubFetch("{not json");
    expect((await failure(loadIndex())).kind).toBe("parse");
  });

  it("reports a JSON array as a parse error", async () => {
    stubFetch("[]");
    expect((await failure(loadIndex())).kind).toBe("parse");
  });

  it("rejects another schema_version", async () => {
    const index = JSON.parse(golden("index.json")) as Record<string, unknown>;
    stubFetch(JSON.stringify({ ...index, schema_version: 2 }));
    const error = await failure(loadIndex());
    expect(error.kind).toBe("version");
    expect(error.message).toContain("schema_version 2");
  });

  it("rejects an index without a leagues list", async () => {
    stubFetch(JSON.stringify({ schema_version: SCHEMA_VERSION }));
    expect((await failure(loadIndex())).kind).toBe("parse");
  });

  it("reports an unreachable server as a network error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("fetch failed");
      }),
    );
    expect((await failure(loadIndex())).kind).toBe("network");
  });

  it("passes an abort through unchanged rather than as a network error", async () => {
    const controller = new AbortController();
    controller.abort();
    const abort = new DOMException("aborted", "AbortError");
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw abort;
      }),
    );
    await expect(loadIndex(controller.signal)).rejects.toBe(abort);
  });
});

describe("loadLeague", () => {
  it("loads a league file by code", async () => {
    const fetchMock = stubFetch(golden("leagues/E0.json"));
    const league = await loadLeague("E0");
    expect(fetchMock.mock.calls[0]?.[0]).toBe(dataUrl("leagues/E0.json"));
    expect(league.league.code).toBe("E0");
    expect(league.teams.length).toBeGreaterThan(0);
  });

  it("rejects a league file without teams", async () => {
    stubFetch(JSON.stringify({ schema_version: SCHEMA_VERSION, gg_by_matchday: [] }));
    expect((await failure(loadLeague("D1"))).kind).toBe("parse");
  });
});

describe("loadFindings", () => {
  it("loads findings.json", async () => {
    const fetch = stubGoldenFetch();
    const findings = await loadFindings();
    expect(fetch).toHaveBeenCalledWith(expect.stringMatching(/\/data\/findings\.json$/), {});
    expect(findings.seasons).toHaveLength(16);
    expect(findings.rules.map((r) => r.id)).toEqual([
      "baseline",
      "season_averages",
      "after_a_blank",
    ]);
  });

  it("checks the schema version and shape", async () => {
    const findings = JSON.parse(golden("findings.json"));
    stubFetch(JSON.stringify({ ...findings, schema_version: 2 }));
    expect((await failure(loadFindings())).kind).toBe("version");
    stubFetch(JSON.stringify({ ...findings, rules: null }));
    expect((await failure(loadFindings())).kind).toBe("parse");
  });

  it("reports a findings.json that isn't there yet as unpublished", async () => {
    stubFetch("Not found", 404);
    expect((await failure(loadFindings())).kind).toBe("unpublished");
  });
});

describe("team pages", () => {
  it("loads the index, league and matches files together", async () => {
    const fetch = stubGoldenFetch();
    const data = await loadTeamPage("E0", "nottm-forest");
    expect(data.team?.team).toBe("Nott'm Forest");
    expect(data.matches.matches.length).toBe(data.league.overview.matches);
    const urls = fetch.mock.calls.map(([url]) => url.split("/data/")[1]);
    expect(urls.sort()).toEqual(["index.json", "leagues/E0.json", "matches/E0.json"]);
  });

  it("returns no team for an unknown slug instead of failing", async () => {
    stubGoldenFetch();
    const data = await loadTeamPage("E0", "real-madrid");
    expect(data.team).toBeNull();
    expect(data.slug).toBe("real-madrid");
  });

  it("rejects an unknown league with a 404", async () => {
    stubGoldenFetch();
    const error: unknown = await loadTeamPage("XX", "arsenal").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(Response);
    expect((error as Response).status).toBe(404);
  });

  it("checks the matches file's shape", async () => {
    stubFetch(JSON.stringify({ schema_version: SCHEMA_VERSION, matches: "none" }));
    expect((await failure(loadMatches("E0"))).kind).toBe("parse");
  });
});

describe("fixtures pages", () => {
  it("loads the index, league and fixtures files together", async () => {
    const fetch = stubGoldenFetch();
    const data = await loadFixturesPage("E0");
    expect(data.league.league.code).toBe("E0");
    expect(data.fixtures?.window.kind).toBe("weekend");
    const urls = fetch.mock.calls.map(([url]) => url.split("/data/")[1]);
    expect(urls.sort()).toEqual(["fixtures.json", "index.json", "leagues/E0.json"]);
  });

  it("treats a fixtures.json that isn't published yet as no fixtures, not an error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.endsWith("/fixtures.json")
          ? new Response("Not found", { status: 404 })
          : new Response(golden(url.split("/data/")[1] ?? "")),
      ),
    );
    const data = await loadFixturesPage("SP1");
    expect(data.fixtures).toBeNull();
    expect(data.league.league.code).toBe("SP1");
  });

  it("still fails on other fixtures.json errors", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.endsWith("/fixtures.json")
          ? new Response("oops", { status: 500 })
          : new Response(golden(url.split("/data/")[1] ?? "")),
      ),
    );
    expect((await failure(loadFixturesPage("E0"))).kind).toBe("http");
  });

  it("rejects an unknown league with a 404", async () => {
    stubGoldenFetch();
    const error: unknown = await loadFixturesPage("XX").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(Response);
    expect((error as Response).status).toBe(404);
  });

  it("checks the fixtures file's version and shape", async () => {
    stubFetch(JSON.stringify({ schema_version: SCHEMA_VERSION, competitions: {} }));
    expect((await failure(loadFixtures())).kind).toBe("parse");
    stubFetch(JSON.stringify({ schema_version: 2, competitions: [] }));
    expect((await failure(loadFixtures())).kind).toBe("version");
  });
});
