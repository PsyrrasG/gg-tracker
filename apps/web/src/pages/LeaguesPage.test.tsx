import { render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { routes } from "../routes.tsx";
import { golden, stubFetch } from "../test-utils.ts";

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
}

function expectFooter() {
  const footer = screen.getByRole("contentinfo");
  expect(within(footer).getByRole("link", { name: "football-data.co.uk" })).toBeTruthy();
  expect(within(footer).getByText(/not betting advice/)).toBeTruthy();
  expect(within(footer).getByRole("link", { name: "BeGambleAware" })).toBeTruthy();
}

describe("LeaguesPage", () => {
  it("lists the four leagues from index.json", async () => {
    stubFetch(golden("index.json"));
    renderAt("/");
    const names = ["Premier League", "La Liga", "Serie A", "Bundesliga"];
    for (const name of names) {
      expect(await screen.findByRole("heading", { name })).toBeTruthy();
    }
    expect(screen.getByRole("heading", { level: 1, name: "Season 2026-27" })).toBeTruthy();
    expect(screen.getByText(/E0 · 130 matches · last match 2026-12-03/)).toBeTruthy();
    expect(screen.getByText("Data updated 8 Dec 2026, 00:00 UTC")).toBeTruthy();
    expectFooter();
  });

  it("shows a friendly error, and keeps the footer, when the data is a newer version", async () => {
    const index = JSON.parse(golden("index.json")) as Record<string, unknown>;
    stubFetch(JSON.stringify({ ...index, schema_version: 99 }));
    renderAt("/");
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(/newer version than this page understands/)).toBeTruthy();
    expect(within(alert).getByRole("button", { name: "Try again" })).toBeTruthy();
    expectFooter();
  });

  it("shows a friendly error when the data can't be fetched", async () => {
    stubFetch("Not found", 404);
    renderAt("/");
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(/isn't available right now/)).toBeTruthy();
  });

  it("has a not-found page inside the layout", async () => {
    stubFetch(golden("index.json"));
    renderAt("/nowhere");
    expect(await screen.findByText(/That page doesn't exist/)).toBeTruthy();
    expectFooter();
  });
});
