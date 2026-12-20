import { expect, type Page, test } from "@playwright/test";
import { expectNoA11yViolations } from "./a11y.ts";

/**
 * End-to-end journeys against a production build with the golden fixture data
 * (ADR-0010). Each page is also scanned with axe for WCAG 2.1 AA violations once it has
 * settled: heading shown and the lazy chart loaded.
 */

/** Wait until a league page has its table and its lazy-loaded chart. */
async function leagueSettled(page: Page, name: string): Promise<void> {
  await expect(page.getByRole("heading", { level: 1, name: new RegExp(name) })).toBeVisible();
  await expect(page.getByRole("heading", { name: "GG % By Matchday" })).toBeVisible();
  await expect(page.locator(".recharts-surface").first()).toBeVisible();
}

const currentRunSort = (page: Page) =>
  page.getByRole("button", { name: /^Sort by Current Run \(all/ });

test("/ redirects to the Premier League", async ({ page }) => {
  await page.goto("./");
  await expect(page).toHaveURL(/#\/league\/E0$/);
  await leagueSettled(page, "Premier League");
  await expect(page).toHaveTitle(/Premier League/);
  // The wide table scrolls inside its own box; nothing in it (screen-reader text
  // included) may widen the page.
  const pageOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(pageOverflow).toBe(0);
  await expectNoA11yViolations(page);
});

test("sorting by current run puts the sort in the URL", async ({ page }) => {
  await page.goto("./#/league/E0");
  await leagueSettled(page, "Premier League");
  await currentRunSort(page).click();
  await expect(page).toHaveURL(/[?&]sort=all\.current_run/);
  await expect(page.locator("th", { has: currentRunSort(page) })).toHaveAttribute(
    "aria-sort",
    /ascending|descending/,
  );
  await expectNoA11yViolations(page);
});

/** How far an element's content is wider than its box, in px. */
const overflowX = (page: Page, selector: string) =>
  page.locator(selector).evaluate((el) => el.scrollWidth - el.clientWidth);

const TABLE_BOX = 'section[aria-label$="team table"]';

for (const width of [1280, 390]) {
  test(`every table view keeps the page in place at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("./#/league/E0");
    await leagueSettled(page, "Premier League");
    await expectNoA11yViolations(page);
    for (const name of ["Overall", "Home", "Away", "All Groups"]) {
      await page.getByRole("button", { name, exact: true }).click();
      await expect(page.getByRole("button", { name, exact: true })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
      expect(await overflowX(page, "html"), name).toBe(0);
      if (name === "Home") await expectNoA11yViolations(page);
    }
  });
}

for (const league of ["E0", "SP1", "I1", "D1"]) {
  test(`one group of ${league} fits 1280 px without scrolling`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 844 });
    for (const view of ["overall", "home", "away"]) {
      await page.goto(`./#/league/${league}?view=${view}`);
      await expect(page.locator(`${TABLE_BOX} tbody tr`).first()).toBeVisible();
      await expect(page.locator(`${TABLE_BOX} th[scope=colgroup]`)).toHaveCount(4);
      expect(await overflowX(page, TABLE_BOX), view).toBe(0);
    }
  });
}

test("switching league keeps the sort", async ({ page }) => {
  await page.goto("./#/league/E0");
  await leagueSettled(page, "Premier League");
  await currentRunSort(page).click();
  const search = new URL(page.url().replace("#/", "")).search;
  expect(search).toContain("sort=all.current_run");

  await page
    .getByRole("navigation", { name: "Leagues" })
    .getByRole("link", { name: "Serie A" })
    .click();
  await leagueSettled(page, "Serie A");
  await expect(page).toHaveURL(/#\/league\/I1\?/);
  expect(new URL(page.url().replace("#/", "")).search).toBe(search);
  await expect(page.locator("th", { has: currentRunSort(page) })).toHaveAttribute(
    "aria-sort",
    /ascending|descending/,
  );
  await expectNoA11yViolations(page);
});

test("a team name opens its page, and an opponent link opens the opponent's", async ({ page }) => {
  await page.goto("./#/league/E0");
  await leagueSettled(page, "Premier League");
  await page.getByRole("link", { name: "Arsenal", exact: true }).first().click();

  await expect(page).toHaveURL(/#\/league\/E0\/team\/arsenal$/);
  await expect(page.getByRole("heading", { level: 1, name: "Arsenal" })).toBeVisible();
  await expect(page).toHaveTitle(/Arsenal/);
  await expectNoA11yViolations(page);

  const results = page.getByRole("region", { name: "Results" });
  const opponent = results.getByRole("table").getByRole("link").first();
  const name = (await opponent.textContent())?.trim() ?? "";
  expect(name).not.toBe("");
  await opponent.click();
  await expect(page).toHaveURL(/#\/league\/E0\/team\/[a-z0-9-]+$/);
  await expect(page).not.toHaveURL(/team\/arsenal$/);
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expectNoA11yViolations(page);
});

test("the findings page renders its sections", async ({ page }) => {
  await page.goto("./#/findings");
  await expect(page.getByRole("heading", { level: 1, name: /Is A Goal Ever/ })).toBeVisible();
  for (const id of ["team-level", "rules", "seasons", "limits"]) {
    await expect(page.locator(`h2#${id}`)).toBeVisible();
  }
  await expect(page.getByRole("heading", { name: "Responsible Gambling" })).toBeVisible();
  await expect(page.locator(".recharts-surface").first()).toBeVisible();
  await expect(page).toHaveTitle("Findings · gg-tracker");
  await expectNoA11yViolations(page);
});

test("the reports list opens a report", async ({ page }) => {
  // The e2e build (--mode e2e) lists the grounding check's fixture report as 2026-W50.
  await page.goto("./#/reports");
  await expect(page.getByRole("heading", { level: 1, name: "Weekly Reports" })).toBeVisible();
  await expectNoA11yViolations(page);
  await page.getByRole("link", { name: /Week 50, 2026/ }).click();
  await expect(page).toHaveURL(/#\/reports\/2026-W50$/);
  await expect(page.getByRole("heading", { level: 1, name: /^Week 50:/ })).toBeVisible();
  for (const league of ["Premier League", "La Liga", "Serie A", "Bundesliga"]) {
    await expect(page.getByRole("heading", { level: 2, name: league })).toBeVisible();
  }
  await expect(page).toHaveTitle("Week 50, 2026 · Weekly Reports · gg-tracker");
  await expectNoA11yViolations(page);
  // A link into the site stays in the app.
  await page.getByRole("link", { name: "findings page" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: /Is A Goal Ever/ })).toBeVisible();
});

for (const [width, columns] of [
  [1280, 2],
  [390, 1],
] as const) {
  test(`a report shows a card per league, ${columns} to a row at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("./#/reports/2026-W50");
    const article = page.getByRole("article");
    const cards = article.locator("section");
    await expect(cards).toHaveCount(4);
    await expect(cards.locator("h2 svg[data-icon]")).toHaveCount(4);
    const boxes = await Promise.all((await cards.all()).map((card) => card.boundingBox()));
    expect(new Set(boxes.map((box) => Math.round(box?.x ?? 0))).size).toBe(columns);
    expect(new Set(boxes.map((box) => Math.round(box?.y ?? 0))).size).toBe(4 / columns);
    // The responsible-gambling note is below the cards, not in the last one.
    await expect(cards.getByRole("link", { name: "BeGambleAware" })).toHaveCount(0);
    const note = await article.getByRole("link", { name: "BeGambleAware" }).boundingBox();
    const last = boxes.at(-1);
    expect(note?.y).toBeGreaterThan((last?.y ?? 0) + (last?.height ?? 0));
    expect(await overflowX(page, "html")).toBe(0);
    await expectNoA11yViolations(page);
  });
}

test("an unknown league shows a friendly message", async ({ page }) => {
  await page.goto("./#/league/XX");
  await expect(page.getByRole("alert")).toContainText("There's no league with that code");
  await expectNoA11yViolations(page);
});

test("an unknown team shows a friendly message", async ({ page }) => {
  await page.goto("./#/league/E0/team/not-a-team");
  await expect(page.getByRole("heading", { level: 1, name: "Team Not Found" })).toBeVisible();
  await expect(page.getByRole("link", { name: "See every Premier League team" })).toBeVisible();
  await expect(page).toHaveTitle(/Team Not Found/);
  await expectNoA11yViolations(page);
});

test.describe("the site header", () => {
  test("works on a phone: no page overflow, the tabs scroll in their own strip", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("./#/league/E0");
    await leagueSettled(page, "Premier League");
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
    const nav = page.getByRole("navigation", { name: "Site" });
    await expect(nav.getByRole("link")).toHaveText([
      "League Tables",
      "Fixtures",
      "Weekly Reports",
      "Findings",
    ]);
    // Keyboard: Weekly Reports is reachable and opens its page.
    await nav.getByRole("link", { name: "Weekly Reports" }).focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/#\/reports$/);
    await expect(nav.getByRole("link", { name: "Weekly Reports" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await expectNoA11yViolations(page);
  });

  for (const width of [1280, 390]) {
    test(`passes axe in dark mode at ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await page.emulateMedia({ colorScheme: "dark" });
      await page.goto("./#/league/E0");
      await leagueSettled(page, "Premier League");
      // The dark header: its site name turns white.
      const brand = page.locator("header").first().getByText("gg-tracker", { exact: true });
      await expect(brand).toHaveCSS("color", "rgb(255, 255, 255)");
      await expectNoA11yViolations(page);
    });
  }
});
