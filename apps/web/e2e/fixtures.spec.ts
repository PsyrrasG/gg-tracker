import { expect, type Page, test } from "@playwright/test";
import { expectNoA11yViolations } from "./a11y.ts";

/**
 * The Fixtures page (ADR-0015) on the golden data: fixtures.json for the weekend of
 * 18-21 Dec 2026. The clock is fixed at Saturday noon and the browser runs in London,
 * so what's hidden and the times shown are deterministic.
 */
const SATURDAY_NOON = new Date("2026-12-19T12:00:00Z");

test.use({ timezoneId: "Europe/London" });

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(SATURDAY_NOON);
});

const fixturesTable = (page: Page) => page.getByRole("table", { name: /Premier League fixtures/ });

test.describe("on a laptop (1280 px)", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("#/fixtures opens the Premier League Table, which scrolls in its own box", async ({
    page,
  }) => {
    await page.goto("./#/fixtures");
    await expect(page).toHaveURL(/#\/fixtures\/E0$/);
    await expect(page).toHaveTitle("Premier League Fixtures · gg-tracker");
    const table = fixturesTable(page);
    await expect(table).toBeVisible();
    await expect(page.getByRole("article")).toHaveCount(0); // the cards are hidden

    const region = page.getByRole("region", { name: "Fixtures table" });
    // Names on one line make the table wider than a laptop: it scrolls sideways inside
    // its focusable region, and the page itself never does.
    await expect(region).toHaveAttribute("tabindex", "0");
    await expect(region).toHaveCSS("overflow-x", "auto");
    const pageOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(pageOverflow).toBe(0);
    await expectNoA11yViolations(page);
  });

  test("rows are mirrored around the fixture, newest result nearest the centre", async ({
    page,
  }) => {
    await page.goto("./#/fixtures/E0");
    const table = fixturesTable(page);
    await expect(table).toBeVisible();
    // No date rows: the date is in each fixture's row header (tooltip and name).
    await expect(table.locator('th[scope="rowgroup"]')).toHaveCount(0);
    await expect(table.locator("tbody")).toHaveCount(3); // one per day
    const first = table.locator("tbody tr").first();
    // The time is not shown in the cell (it's in a tooltip and in screen-reader text).
    await expect(first.locator('th[scope="row"]')).toHaveText(/12:30,\s*Man City vs Man United/);
    await expect(first.locator('th[scope="row"] time')).toHaveCount(0);
    const cells = first.locator("td, th");
    await expect(cells).toHaveCount(19);
    // Matches at the outer edges on both sides.
    await expect(cells.nth(0)).toHaveText("13");
    await expect(cells.nth(18)).toHaveText("13");
    // The home venue's Last 5 sits just left of the centre, oldest first; the away
    // venue's just right of it, newest first.
    await expect(cells.nth(8).getByRole("list")).toHaveAttribute(
      "aria-label",
      "Last 5, oldest first: GG, GG, NG, GG, NG",
    );
    await expect(cells.nth(10).getByRole("list")).toHaveAttribute(
      "aria-label",
      "Last 5, newest first: GG, NG, NG, GG, GG",
    );
    await expect(table.getByText("Postponed", { exact: true })).toBeVisible();
  });

  test("the match cell shows the kick-off in a tooltip on hover and keyboard focus", async ({
    page,
  }) => {
    await page.goto("./#/fixtures/E0");
    const table = fixturesTable(page);
    const cell = table.getByRole("rowheader", { name: /Nott'm Forest\s+vs\s+Brighton/ });
    const tooltip = page.getByTestId("kickoff-tooltip");
    await expect(tooltip).toHaveCount(0);
    await cell.hover();
    await expect(tooltip).toHaveText(
      "Nott'm Forest vs Brighton Sunday 20 December, 14:00 (provisional)",
    );
    await page.mouse.move(0, 0);
    await expect(tooltip).toHaveCount(0);
    await cell.focus();
    await expect(tooltip).toBeVisible();
    await expectNoA11yViolations(page); // scanned with the tooltip open
    await page.keyboard.press("Escape");
    await expect(tooltip).toHaveCount(0);
  });

  test("every vs sits on one centreline, and a long name is truncated", async ({ page }) => {
    const longName = "A Football Club With A Remarkably Long Name";
    await page.route("**/data/fixtures.json", async (route) => {
      const response = await route.fetch();
      const text = await response.text();
      await route.fulfill({ response, body: text.replaceAll('"Tottenham"', `"${longName}"`) });
    });
    await page.goto("./#/fixtures/E0");
    const table = fixturesTable(page);
    const vs = table.getByText("vs", { exact: true });
    await expect(vs).toHaveCount(4); // the long name and the postponed fixture included
    const centres = await vs.evaluateAll((els) =>
      els.map((el) => {
        const box = el.getBoundingClientRect();
        return box.x + box.width / 2;
      }),
    );
    expect(Math.max(...centres) - Math.min(...centres)).toBeLessThan(1);

    const link = table.getByRole("link", { name: longName });
    const cut = (el: Element) => el.scrollWidth > el.clientWidth;
    expect(await link.evaluate(cut)).toBe(true);
    await expect(link).toHaveCSS("text-overflow", "ellipsis");
    for (const name of ["Nott'm Forest", "Man United"]) {
      expect(await table.getByRole("link", { name }).evaluate(cut), name).toBe(false);
    }
    await page.keyboard.press("Tab"); // so that focus() counts as keyboard focus
    await link.focus();
    await expect(page.getByTestId("kickoff-tooltip")).toContainText(`Liverpool vs ${longName}`);
    await expect(link).toHaveCSS("text-decoration-line", "none");
    await expect(link).toHaveCSS("outline-style", "solid");
    await expect(link).toHaveCSS("outline-width", "2px");
    await expectNoA11yViolations(page);
  });

  test("a team name opens its team page", async ({ page }) => {
    await page.goto("./#/fixtures/E0");
    await fixturesTable(page).getByRole("link", { name: "Liverpool" }).click();
    await expect(page).toHaveURL(/#\/league\/E0\/team\/liverpool$/);
    await expect(page.getByRole("heading", { level: 1, name: "Liverpool" })).toBeVisible();
  });

  test("a league with no fixtures names the window", async ({ page }) => {
    await page.goto("./#/fixtures/E0");
    await page
      .getByRole("navigation", { name: "Leagues" })
      .getByRole("link", { name: "Serie A" })
      .click();
    await expect(page).toHaveURL(/#\/fixtures\/I1$/);
    await expect(
      page.getByText(
        "No Serie A fixtures in this window: weekend (Fri–Mon), Fri 18 – Mon 21 December.",
      ),
    ).toBeVisible();
    await expectNoA11yViolations(page);
  });

  test("before fixtures.json is published, the page says so", async ({ page }) => {
    await page.route("**/data/fixtures.json", (route) =>
      route.fulfill({ status: 404, body: "Not found" }),
    );
    await page.goto("./#/fixtures/SP1");
    await expect(page.getByText("No fixtures published yet.", { exact: false })).toBeVisible();
    await expect(page.getByRole("alert")).toHaveCount(0);
    await expectNoA11yViolations(page);
  });
});

test.describe("on a touch screen wide enough for the table", () => {
  test.use({ viewport: { width: 1280, height: 800 }, hasTouch: true });

  test("tapping a match cell shows its kick-off", async ({ page }) => {
    await page.goto("./#/fixtures/E0");
    const cell = fixturesTable(page).getByRole("rowheader", { name: /Liverpool\s+vs\s+Tottenham/ });
    // Tap the cell's edge, away from the team links.
    await cell.tap({ position: { x: 4, y: 4 } });
    await expect(page.getByTestId("kickoff-tooltip")).toHaveText(
      "Liverpool vs Tottenham Saturday 19 December, 15:00",
    );
    await expect(page).toHaveURL(/#\/fixtures\/E0$/);
  });
});

test.describe("on a phone (390 px)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("shows a card per fixture instead of the table", async ({ page }) => {
    await page.goto("./#/fixtures/E0");
    const card = page.getByRole("article", { name: "Man City vs Man United, 12:30" });
    await expect(card).toBeVisible();
    await expect(page.getByRole("article")).toHaveCount(4);
    await expect(fixturesTable(page)).toBeHidden();
    await expect(
      page.getByRole("heading", { level: 2, name: "Saturday 19 December" }),
    ).toBeVisible();
    await expect(card.getByRole("link", { name: "Man City" })).toBeVisible();
    const pageOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(pageOverflow).toBe(0);
    await expectNoA11yViolations(page);
  });
});
