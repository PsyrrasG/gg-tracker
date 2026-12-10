/**
 * Render the Open Graph image, assets/og-image.svg, to public/og.png (1200×630).
 *
 *   node scripts/og-image.ts
 *
 * It uses Playwright's Chromium (already a dev dependency for the e2e tests), so there is
 * no image library to add. The PNG is committed; rerun this after editing the SVG.
 */
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const here = path.dirname(fileURLToPath(import.meta.url));
export const OG_SVG = path.resolve(here, "../assets/og-image.svg");
export const OG_PNG = path.resolve(here, "../public/og.png");
export const OG_WIDTH = 1200;
export const OG_HEIGHT = 630;

/** Width and height from a PNG's IHDR chunk. */
export function pngSize(png: Uint8Array): { width: number; height: number } {
  const view = new DataView(png.buffer, png.byteOffset, png.byteLength);
  const signature = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
  if (!signature.every((byte, i) => png[i] === byte)) throw new Error("not a PNG");
  return { width: view.getUint32(16), height: view.getUint32(20) };
}

async function main(): Promise<void> {
  const svg = await readFile(OG_SVG, "utf8");
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: OG_WIDTH, height: OG_HEIGHT } });
    await page.setContent(`<!doctype html><html><body style="margin:0">${svg}</body></html>`, {
      waitUntil: "load",
    });
    await page.locator("svg").screenshot({ path: OG_PNG });
  } finally {
    await browser.close();
  }
  console.log(`wrote ${path.relative(process.cwd(), OG_PNG)}`);
}

if (import.meta.main) {
  await main();
}
