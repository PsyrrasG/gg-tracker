import { readFileSync } from "node:fs";
import path from "node:path";
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DEFAULT_DESCRIPTION, PageTitle, pageTitle } from "./PageTitle.tsx";

const description = () =>
  document.head.querySelector<HTMLMetaElement>('meta[name="description"]')?.content;

describe("PageTitle", () => {
  it("joins the parts, most specific first, and ends with the site name", () => {
    expect(pageTitle("Arsenal", "Premier League")).toBe("Arsenal · Premier League · gg-tracker");
    expect(pageTitle()).toBe("gg-tracker");
  });

  it("sets document.title", () => {
    render(<PageTitle parts={["Serie A GG/NG stats"]} />);
    expect(document.title).toBe("Serie A GG/NG stats · gg-tracker");
  });

  it("sets the meta description, and resets it to the default on pages without one", () => {
    const { rerender } = render(<PageTitle parts={["A"]} description="About A." />);
    expect(description()).toBe("About A.");
    expect(document.head.querySelectorAll('meta[name="description"]')).toHaveLength(1);
    rerender(<PageTitle parts={["B"]} />);
    expect(description()).toBe(DEFAULT_DESCRIPTION);
    expect(document.head.querySelectorAll('meta[name="description"]')).toHaveLength(1);
  });

  it("uses index.html's static description as the default", () => {
    const html = readFileSync(path.resolve(import.meta.dirname, "../../index.html"), "utf8");
    const match = /<meta\s+name="description"\s+content="([^"]+)"/.exec(html);
    expect(match?.[1]).toBe(DEFAULT_DESCRIPTION);
  });
});
