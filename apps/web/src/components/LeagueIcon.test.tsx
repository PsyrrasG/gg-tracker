import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { routes } from "../routes.tsx";
import { stubGoldenFetch } from "../test-utils.ts";
import type { League } from "../types/generated.ts";
import { COMPETITION_ICONS, CompetitionIcon, LeagueLabel } from "./LeagueIcon.tsx";

const LEAGUES: League[] = ["E0", "SP1", "I1", "D1"];

describe("LeagueIcon", () => {
  it("gives every league its national flag", () => {
    expect(LEAGUES.map((code) => COMPETITION_ICONS[code])).toEqual([
      { kind: "flag", flag: "eng" },
      { kind: "flag", flag: "esp" },
      { kind: "flag", flag: "ita" },
      { kind: "flag", flag: "ger" },
    ]);
  });

  it("is decorative: hidden, with the name as text beside it", () => {
    const { container } = render(<LeagueLabel code="SP1" name="La Liga" />);
    const svg = container.querySelector("svg");
    expect(svg?.getAttribute("aria-hidden")).toBe("true");
    expect(svg?.getAttribute("focusable")).toBe("false");
    expect(svg?.dataset.icon).toBe("esp");
    expect(container.textContent).toBe("La Liga");
  });

  it("has a generic trophy ready for a cup", () => {
    const { container } = render(<CompetitionIcon spec={{ kind: "trophy" }} />);
    expect(container.querySelector("svg")?.dataset.icon).toBe("trophy");
  });

  it("shows before each league tab and the heading, without changing their names", async () => {
    stubGoldenFetch();
    render(
      <RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/league/I1"] })} />,
    );
    const heading = await screen.findByRole("heading", { level: 1 });
    expect(heading.querySelector("svg")?.dataset.icon).toBe("ita");
    const nav = screen.getByRole("navigation", { name: "Leagues" });
    const tabs = [...nav.querySelectorAll("a")];
    expect(tabs.map((a) => a.textContent)).toEqual([
      "Premier League",
      "La Liga",
      "Serie A",
      "Bundesliga",
    ]);
    expect(tabs.map((a) => a.querySelector("svg")?.dataset.icon)).toEqual([
      "eng",
      "esp",
      "ita",
      "ger",
    ]);
  });
});
