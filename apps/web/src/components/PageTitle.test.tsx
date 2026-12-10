import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PageTitle, pageTitle } from "./PageTitle.tsx";

describe("PageTitle", () => {
  it("joins the parts, most specific first, and ends with the site name", () => {
    expect(pageTitle("Arsenal", "Premier League")).toBe("Arsenal · Premier League · gg-tracker");
    expect(pageTitle()).toBe("gg-tracker");
  });

  it("sets document.title", () => {
    render(<PageTitle parts={["Serie A GG/NG stats"]} />);
    expect(document.title).toBe("Serie A GG/NG stats · gg-tracker");
  });
});
