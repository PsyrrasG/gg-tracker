/**
 * Check the built site's gzip sizes against bundle-budget.json.
 *
 *   node scripts/bundle-budget.ts           exit 1 if any size is over budget
 *   node scripts/bundle-budget.ts --write   set the budget to today's sizes + 10 %
 *
 * Run after `pnpm build`. It reads dist/index.html to find the entry JS and CSS; every
 * other JS file in dist/assets/ is a lazy chunk (the charts). Sizes are gzip level 9, in
 * kB (1000 bytes). With $GITHUB_STEP_SUMMARY set, the table goes to the job summary too.
 */
import { appendFile, readdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

const here = path.dirname(fileURLToPath(import.meta.url));
export const DIST = path.resolve(here, "../dist");
export const BUDGET_FILE = path.resolve(here, "../bundle-budget.json");

export const METRICS = ["entryJs", "largestLazyJs", "totalJs", "css"] as const;
export type Metric = (typeof METRICS)[number];
export type Sizes = Record<Metric, number>;

const LABELS: Record<Metric, string> = {
  entryJs: "Entry JS (loaded on every page)",
  largestLazyJs: "Largest lazy JS chunk",
  totalJs: "All JS",
  css: "CSS",
};

export type Asset = { file: string; gzipBytes: number };

/** The asset file names index.html loads directly (entry script and stylesheets). */
export function entryAssets(indexHtml: string): Set<string> {
  const names = new Set<string>();
  for (const match of indexHtml.matchAll(/(?:src|href)="[^"]*\/assets\/([^"/]+)"/g)) {
    if (match[1]) names.add(match[1]);
  }
  return names;
}

/** Sum the assets into the budgeted metrics, in bytes. */
export function measure(assets: Asset[], entries: Set<string>): Sizes {
  const sizes: Sizes = { entryJs: 0, largestLazyJs: 0, totalJs: 0, css: 0 };
  for (const { file, gzipBytes } of assets) {
    if (file.endsWith(".css")) {
      sizes.css += gzipBytes;
    } else if (file.endsWith(".js")) {
      sizes.totalJs += gzipBytes;
      if (entries.has(file)) sizes.entryJs += gzipBytes;
      else sizes.largestLazyJs = Math.max(sizes.largestLazyJs, gzipBytes);
    }
  }
  return sizes;
}

export type Row = { metric: Metric; kB: number; budgetKB: number; over: boolean };

/** Compare measured bytes with a budget in kB. */
export function compare(sizes: Sizes, budgetKB: Sizes): Row[] {
  return METRICS.map((metric) => {
    const kB = sizes[metric] / 1000;
    return { metric, kB, budgetKB: budgetKB[metric], over: kB > budgetKB[metric] };
  });
}

/** Today's sizes plus 10 %, rounded up to a whole kB. */
export function proposeBudget(sizes: Sizes): Sizes {
  const out = {} as Sizes;
  for (const metric of METRICS) out[metric] = Math.ceil((sizes[metric] / 1000) * 1.1);
  return out;
}

export function table(rows: Row[]): string {
  const lines = ["| Asset | gzip kB | Budget kB | |", "|---|---:|---:|---|"];
  for (const r of rows) {
    lines.push(
      `| ${LABELS[r.metric]} | ${r.kB.toFixed(1)} | ${r.budgetKB} | ${r.over ? "❌ over" : "✅"} |`,
    );
  }
  return lines.join("\n");
}

export function parseBudget(text: string): Sizes {
  const data: unknown = JSON.parse(text);
  if (typeof data !== "object" || data === null) throw new Error("budget must be an object");
  const record = data as Record<string, unknown>;
  const out = {} as Sizes;
  for (const metric of METRICS) {
    const value = record[metric];
    if (typeof value !== "number" || !(value > 0)) {
      throw new Error(`bundle-budget.json: "${metric}" must be a positive number of kB`);
    }
    out[metric] = value;
  }
  return out;
}

async function readAssets(dist: string): Promise<Asset[]> {
  const dir = path.join(dist, "assets");
  const files = (await readdir(dir)).filter((f) => f.endsWith(".js") || f.endsWith(".css"));
  return Promise.all(
    files.map(async (file) => ({
      file,
      gzipBytes: gzipSync(await readFile(path.join(dir, file)), { level: 9 }).length,
    })),
  );
}

async function main(argv: string[]): Promise<number> {
  const indexHtml = await readFile(path.join(DIST, "index.html"), "utf8").catch(() => null);
  if (indexHtml === null) {
    console.error("dist/index.html not found. Run `pnpm build` first.");
    return 1;
  }
  const sizes = measure(await readAssets(DIST), entryAssets(indexHtml));
  if (argv.includes("--write")) {
    const budget = proposeBudget(sizes);
    await writeFile(BUDGET_FILE, `${JSON.stringify(budget, null, 2)}\n`, "utf8");
    console.log(`wrote ${path.relative(process.cwd(), BUDGET_FILE)}`);
    return 0;
  }
  const rows = compare(sizes, parseBudget(await readFile(BUDGET_FILE, "utf8")));
  const report = `### Bundle size (gzip)\n\n${table(rows)}\n`;
  console.log(report);
  if (process.env.GITHUB_STEP_SUMMARY) await appendFile(process.env.GITHUB_STEP_SUMMARY, report);
  if (rows.some((r) => r.over)) {
    console.error(
      "Over the bundle budget. Make the bundle smaller (lazy-load, drop a dependency), or, " +
        "if the growth is worth it, raise apps/web/bundle-budget.json in the same PR and say why.",
    );
    return 1;
  }
  return 0;
}

if (import.meta.main) {
  process.exitCode = await main(process.argv.slice(2));
}
