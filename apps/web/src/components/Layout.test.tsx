import { render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { routes } from "../routes.tsx";
import { stubGoldenFetch } from "../test-utils.ts";
import { NAV_ITEMS } from "./Layout.tsx";

function renderAt(path: string) {
  render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />);
}

describe("site header", () => {
  it("lists the sections in order, the brand linking home", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/SP1");
    const nav = await screen.findByRole("navigation", { name: "Site" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((a) => a.textContent)).toEqual([
      "League Tables",
      "Fixtures",
      "Weekly Reports",
      "Findings",
    ]);
    expect(screen.getByRole("link", { name: "gg-tracker" }).getAttribute("href")).toBe("/");
  });

  it("marks exactly one section current, with aria-current and an underline", async () => {
    stubGoldenFetch();
    renderAt("/fixtures/SP1");
    const nav = await screen.findByRole("navigation", { name: "Site" });
    const current = within(nav)
      .getAllByRole("link")
      .filter((a) => a.getAttribute("aria-current") === "page");
    expect(current.map((a) => a.textContent)).toEqual(["Fixtures"]);
    expect(current[0]?.className).toContain("border-sky-600");
  });

  it("counts team pages under League Tables", () => {
    const current = NAV_ITEMS.filter((item) => item.current("/league/E0/team/arsenal"));
    expect(current.map((item) => item.label)).toEqual(["League Tables"]);
    expect(
      NAV_ITEMS.filter((item) => item.current("/reports/2026-W50")).map((i) => i.label),
    ).toEqual(["Weekly Reports"]);
  });

  it("styles itself for dark mode too (the pages stay light for now)", async () => {
    stubGoldenFetch();
    renderAt("/findings");
    const header = (await screen.findByRole("navigation", { name: "Site" })).closest("header");
    expect(header?.className).toContain("dark:bg-slate-900");
  });
});
