/**
 * Stage the golden fixture data into dist-e2e/data/ for the e2e tests (ADR-0010).
 *
 *   node e2e/stage-fixtures.ts
 *
 * It builds a throwaway "data checkout" (the season fixtures plus the 16-season
 * findings file, as findings.json) and copies it in with scripts/stage_site_data.py,
 * the same script and checks the Pages deploy uses for the real data branch.
 *
 * fixtures.json (ADR-0015) is copied in afterwards: stage_site_data.py doesn't know it
 * yet. Step 8.3 (the pipeline) teaches the staging script, and then this copy goes.
 */
import { execFileSync } from "node:child_process";
import { copyFile, cp, mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "../../..");
const fixtures = path.join(repo, "packages/gg-tracker-stats/tests/fixtures");
export const E2E_DIST = path.resolve(here, "../dist-e2e");

async function main(): Promise<void> {
  const checkout = await mkdtemp(path.join(tmpdir(), "gg-e2e-data-"));
  try {
    await cp(path.join(fixtures, "expected"), checkout, { recursive: true });
    await copyFile(
      path.join(fixtures, "expected_findings/findings-1011-2526.json"),
      path.join(checkout, "findings.json"),
    );
    execFileSync(
      "python3",
      ["-I", "scripts/stage_site_data.py", checkout, E2E_DIST, "--schemas", "schemas"],
      { cwd: repo, stdio: "inherit" },
    );
    await copyFile(
      path.join(fixtures, "expected_fixtures/fixtures.json"),
      path.join(E2E_DIST, "data/fixtures.json"),
    );
  } finally {
    await rm(checkout, { recursive: true, force: true });
  }
}

if (import.meta.main) {
  await main();
}
