import { readFile } from "node:fs/promises";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { OG_HEIGHT, OG_PNG, OG_SVG, OG_WIDTH, pngSize } from "./og-image.ts";

const indexHtml = () => readFile(path.resolve(import.meta.dirname, "../index.html"), "utf8");

describe("Open Graph image and meta tags", () => {
  it("the committed og.png is 1200×630", async () => {
    expect(pngSize(await readFile(OG_PNG))).toEqual({ width: OG_WIDTH, height: OG_HEIGHT });
  });

  it("the source SVG has the same size", async () => {
    const svg = await readFile(OG_SVG, "utf8");
    expect(svg).toContain(`viewBox="0 0 ${OG_WIDTH} ${OG_HEIGHT}"`);
  });

  it("refuses a file that isn't a PNG", () => {
    expect(() => pngSize(new TextEncoder().encode("<svg></svg>"))).toThrow(/not a PNG/);
  });

  it("index.html links the favicon and absolute preview images, and stays honest", async () => {
    const html = await indexHtml();
    expect(html).toContain('href="%BASE_URL%favicon.svg"');
    for (const tag of ['property="og:image"', 'name="twitter:image"']) {
      expect(html).toMatch(
        new RegExp(`${tag} content="https://psyrrasg\\.github\\.io/gg-tracker/og\\.png"`),
      );
    }
    expect(html).toContain('content="summary_large_image"');
    expect(html).toMatch(/og:image:width" content="1200"/);
    expect(html).toMatch(/og:image:height" content="630"/);
    expect(html).toContain("not betting advice");
    expect(html.toLowerCase()).not.toMatch(/\bdue\b|predict|tips?\b|sure bet/);
  });
});
