import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { generate, HEADER, mergedSchema, OUTPUT, SCHEMAS_DIR } from "./gen-types.ts";

describe("gen-types", () => {
  it("the committed generated.ts is up to date with schemas/", async () => {
    const committed = await readFile(OUTPUT, "utf8");
    expect(committed, "run `pnpm gen:types`").toBe(await generate());
  });

  it("starts with the do-not-edit header", async () => {
    expect((await generate()).startsWith(HEADER)).toBe(true);
    expect(HEADER).toContain("do not edit");
  });

  it("declares each type once, with no numbered duplicates", async () => {
    const out = await generate();
    const names = [...out.matchAll(/^export (?:interface|type) (\w+)/gm)].map((m) => m[1]);
    expect(new Set(names).size).toBe(names.length);
    expect(names.filter((n) => /\d$/.test(n ?? ""))).toEqual([]);
    expect(names).toEqual(expect.arrayContaining(["IndexFile", "LeagueFile", "League"]));
  });

  it("fails if two schemas define the same name differently", async () => {
    const dir = await mkdtemp(path.join(tmpdir(), "gg-schemas-"));
    for (const name of ["index.schema.json", "league.schema.json"]) {
      const schema = JSON.parse(await readFile(path.join(SCHEMAS_DIR, name), "utf8"));
      if (name === "league.schema.json") schema.$defs.League.enum = ["E0"];
      await writeFile(path.join(dir, name), JSON.stringify(schema));
    }
    await expect(mergedSchema(dir)).rejects.toThrow(/League differs/);
  });
});
