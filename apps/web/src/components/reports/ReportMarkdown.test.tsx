import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { ReportMarkdown, safeUrl } from "./ReportMarkdown.tsx";

function renderMarkdown(markdown: string) {
  const router = createMemoryRouter([
    { path: "/", element: <ReportMarkdown markdown={markdown} /> },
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

describe("safeUrl", () => {
  it("keeps http(s) only", () => {
    expect(safeUrl("https://www.begambleaware.org/")).toBe("https://www.begambleaware.org/");
    expect(safeUrl("javascript:alert(1)")).toBe("");
    expect(safeUrl("/relative")).toBe("");
    expect(safeUrl("data:text/html,x")).toBe("");
  });
});
