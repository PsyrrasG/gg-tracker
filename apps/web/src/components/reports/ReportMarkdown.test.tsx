import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { ReportMarkdown, safeUrl } from "./ReportMarkdown.tsx";

const LEAGUES = [
  { code: "E0", name: "Premier League" },
  { code: "SP1", name: "La Liga" },
] as const;

function renderMarkdown(markdown: string) {
  const router = createMemoryRouter([
    { path: "/", element: <ReportMarkdown markdown={markdown} leagues={LEAGUES} /> },
  ]);
  return render(<RouterProvider router={router} />);
}

describe("ReportMarkdown", () => {
  it("renders the report's headings, lists, bold names and links", () => {
    renderMarkdown(
      "# Week 50\n\n## Premier League\n\n- **Brighton** extended an NG run. See the [findings page](https://psyrrasg.github.io/gg-tracker/#/findings).\n- [BeGambleAware](https://www.begambleaware.org/)\n",
    );
    expect(screen.getByRole("heading", { level: 1, name: "Week 50" })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 2, name: "Premier League" })).toBeTruthy();
    expect(screen.getByText("Brighton").tagName).toBe("STRONG");
    // Site links become in-app links (hash routing in the app, plain path in a memory router).
    expect(screen.getByRole("link", { name: "findings page" }).getAttribute("href")).toBe(
      "/findings",
    );
    const external = screen.getByRole("link", { name: "BeGambleAware" });
    expect(external.getAttribute("href")).toBe("https://www.begambleaware.org/");
    expect(external.getAttribute("rel")).toBe("noopener noreferrer nofollow");
  });

  it("never renders raw HTML", () => {
    const { container } = renderMarkdown(
      '# Hi\n\n<script>alert(1)</script>\n\n<img src=x onerror="alert(1)">\n\nText <b>bold</b> <iframe src="https://example.com"></iframe>\n',
    );
    for (const tag of ["script", "img", "iframe", "b"]) {
      expect(container.querySelector(tag)).toBeNull();
    }
    expect(container.innerHTML).not.toContain("onerror");
    expect(container.textContent).toContain("Text");
  });

  it("drops dangerous and non-http links, keeping their text", () => {
    const { container } = renderMarkdown(
      "[a](javascript:alert(1)) [b](data:text/html,hi) [c](mailto:x@example.com) [d](https://ok.example/)\n",
    );
    const hrefs = [...container.querySelectorAll("a")].map((a) => a.getAttribute("href"));
    expect(hrefs).toEqual(["https://ok.example/"]);
    expect(container.textContent).toContain("a b c d");
  });

  it("unwraps elements a report shouldn't use", () => {
    const { container } = renderMarkdown(
      "![pic](https://example.com/x.png)\n\n### Small\n\n| a |\n|---|\n\n```\ncode\n```\n",
    );
    for (const tag of ["img", "h3", "table", "pre", "code"]) {
      expect(container.querySelector(tag)).toBeNull();
    }
    expect(container.textContent).toContain("Small");
  });
});

describe("ReportMarkdown's league cards", () => {
  const NOTE =
    "*Descriptive statistics, not betting advice. Support: [BeGambleAware](https://www.begambleaware.org/).*";

  /** Each card's heading, flag and text; and the text outside the cards, in order. */
  function layout(container: HTMLElement) {
    const cards = [...container.querySelectorAll("section")];
    const grid = cards[0]?.parentElement ?? null;
    const outside = [...container.children].filter((el) => el !== grid);
    return {
      cards: cards.map((card) => ({
        heading: card.querySelector("h2")?.textContent,
        flag: card.querySelector("h2 svg")?.getAttribute("data-icon") ?? null,
        text: card.textContent?.replaceAll("\n", " ").trim(),
      })),
      above: outside
        .filter((el) => grid && el.compareDocumentPosition(grid) & Node.DOCUMENT_POSITION_FOLLOWING)
        .map((el) => el.textContent),
      below: outside
        .filter((el) => grid && el.compareDocumentPosition(grid) & Node.DOCUMENT_POSITION_PRECEDING)
        .map((el) => el.textContent),
      grid,
    };
  }

  it("puts each section in a card, the headline and intro above, the note below", () => {
    const { container } = renderMarkdown(
      `# Week 51\n\nAn intro.\n\n## Premier League\n\n- One.\n\n## La Liga\n\n- Two.\n\n${NOTE}\n`,
    );
    const { cards, above, below, grid } = layout(container);
    expect(cards.map(({ heading, flag }) => [heading, flag])).toEqual([
      ["Premier League", "eng"],
      ["La Liga", "esp"],
    ]);
    expect(cards[1]?.text).not.toContain("BeGambleAware");
    expect(above).toEqual(["Week 51", "An intro."]);
    expect(below).toEqual([expect.stringContaining("not betting advice")]);
    expect(grid?.className).toContain("lg:grid-cols-2");
  });

  it("gives an unknown heading a card without a flag", () => {
    const { container } = renderMarkdown(
      `# Week 51\n\n## Premier League\n\n- One.\n\n## Eredivisie\n\n- Two.\n\n${NOTE}\n`,
    );
    const { cards, below } = layout(container);
    expect(cards.map(({ heading, flag }) => [heading, flag])).toEqual([
      ["Premier League", "eng"],
      ["Eredivisie", null],
    ]);
    expect(below).toHaveLength(1);
  });

  it("renders a report with no league headings without cards", () => {
    const { container } = renderMarkdown(`# Week 51\n\n- A bullet.\n\n${NOTE}\n`);
    expect(container.querySelector("section, div")).toBeNull();
    expect([...container.children].map((el) => el.tagName)).toEqual(["H1", "UL", "P"]);
  });

  it("keeps ordinary closing paragraphs in their card, and what follows the note below", () => {
    const { container } = renderMarkdown(
      "# Week 51\n\n## La Liga\n\n- Two.\n\nAn *ordinary* paragraph.\n\n*All italics.*\n\n[Site](https://psyrrasg.github.io/gg-tracker/)\n",
    );
    const { cards, below } = layout(container);
    expect(cards[0]?.text).toContain("An ordinary paragraph.");
    expect(below).toEqual(["All italics.", "Site"]);
  });

  it("puts everything in the card when there is no closing note", () => {
    const { container } = renderMarkdown("# Week 51\n\n## La Liga\n\n- Two.\n");
    expect(layout(container).below).toEqual([]);
  });

  it("doesn't let a report write its own wrappers", () => {
    const { container } = renderMarkdown(
      '# Hi\n\n<section><div class="x">\n\nText\n\n</div></section>\n',
    );
    expect(container.querySelector("section, div")).toBeNull();
  });
});

describe("safeUrl", () => {
  it("keeps http(s) only", () => {
    expect(safeUrl("https://www.begambleaware.org/")).toBe("https://www.begambleaware.org/");
    expect(safeUrl("javascript:alert(1)")).toBe("");
    expect(safeUrl("/relative")).toBe("");
    expect(safeUrl("data:text/html,x")).toBe("");
  });
});
