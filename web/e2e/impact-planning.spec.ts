// Planning on Impact (ADR 0016 §7, as amended; the code's impact-areas design with a
// model for a repo and line items for functions), against mocked API routes typed from the contract
// (PRD 12 §9): CR-1067's planning-only shape, LOGIQ reading it, and CR-1042's code with a model
// beside it. Each at 1440, 880 and 390 with axe at 0, closed and with every area and list open, no
// sideways scroll on the phone; then the state mark at one x down area and line item rows, and the
// ledger's figures on one right edge. SHOTS_DIR saves every state.
import { expect, test, type Page } from "@playwright/test";
import { impactOut, type ImpactView } from "../test/cr1042-impact";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const IMPACT = "/requests/?cr=CR-1042&tab=impact";
const SOP = "Demand and Supply Planning v3.4.1 June 2020 (2)";
const IC = "Sales Rewards Planning v1.3.2 Feb 2021";
const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

async function show(page: Page, view: ImpactView) {
  await mockRequests(page, crWorld({ stage: "decided", impact: view }));
  await page.route("**/api/crs/*/impact", (route) =>
    route.fulfill({ contentType: "application/json", body: JSON.stringify(impactOut(view)) }),
  );
  await page.goto(IMPACT);
}

/** Open every area's code or line items, every What it touches and every Show more. */
async function openAll(page: Page) {
  const panel = page.getByRole("tabpanel");
  const closed = panel.getByRole("button", { name: /^Show the (code|line items)/ });
  while ((await closed.count()) > 0) await closed.first().click();
  for (const b of await panel.getByRole("button", { name: /^What it touches/ }).all())
    if (await b.isVisible()) await b.click();
  // A row list's Show more goes once pressed; Data models' is a disclosure that stays, open.
  const more = panel
    .getByRole("button", { name: /^Show \d+ more$/ })
    .and(panel.locator(":not([aria-expanded=true])"));
  while ((await more.count()) > 0) await more.first().click();
  await page.waitForFunction(
    () =>
      document.querySelector('[role="tabpanel"]')?.getAnimations({ subtree: true }).length === 0,
  );
}

const SHOTS: { name: string; view: ImpactView; ready: string; open?: boolean }[] = [
  { name: "p1-planning", view: "planning", ready: "1 area likely changes." },
  { name: "p1-planning-open", view: "planning", ready: "1 area likely changes.", open: true },
  { name: "p2-reading", view: "planning_reading", ready: "is reading the line items" },
  { name: "p3-code-planning", view: "code_planning", ready: "3 areas likely change" },
  { name: "p3-code-planning-open", view: "code_planning", ready: "3 areas likely", open: true },
];

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await show(page, shot.view);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.open) await openAll(page);
      await noAxeViolations(page);
      if (size.width < 400) {
        const over = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
        expect(over, `overflows at ${size.label}`).toBe(false);
      }
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

test("planning only: the models' cards, never a code-only box", async ({ page }) => {
  await show(page, "planning");
  const panel = page.getByRole("tabpanel");
  await expect(panel.getByRole("heading", { name: SOP, level: 2 })).toBeVisible();
  expect(await panel.getByRole("heading", { level: 2 }).allTextContents()).toEqual([
    SOP,
    IC,
    "Linked, with no line item chosen",
    "Models explored",
  ]);
  await expect(panel.getByText("No code system is connected")).toHaveCount(0);
  await expect(panel.getByText(/code connections only/)).toHaveCount(0);
  await expect(panel.getByText("Data models")).toHaveCount(0);
});

for (const size of WIDTHS) {
  test(`edges at ${size.label}: one state column, figures on one edge`, async ({ page }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await show(page, "planning");
    await expect(page.getByText("1 area likely changes.").first()).toBeVisible();
    await openAll(page);
    const xs = await page
      .locator("[role=tabpanel] [data-state-mark]")
      .evaluateAll((marks) =>
        marks
          .filter((m) => m.getClientRects().length > 0)
          .map((m) => Math.round(m.getBoundingClientRect().left)),
      );
    expect(xs.length).toBeGreaterThan(10);
    expect(new Set(xs).size, JSON.stringify(xs)).toBe(1);
    // Each model's ledger: four figures sharing the card's one right edge.
    const rights = await page
      .locator("dd[data-figure]:not(:empty)")
      .evaluateAll((dds) => dds.map((d) => Math.round(d.getBoundingClientRect().right)));
    expect(rights).toHaveLength(8);
    expect(new Set(rights).size).toBe(1);
  });
}

test("keyboard: Show the line items toggles in place, Show more moves focus to the first new row", async ({
  page,
}) => {
  await show(page, "planning");
  const toggle = page.getByRole("button", {
    name: /^Show the line items for Updating product price and cost setup · 7 line items/,
  });
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("button", { name: /^Hide the line items for Updating product price/ }).first(),
  ).toBeFocused();
  const more = page.getByRole("button", { name: "Show 2 more" });
  await more.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator('[data-area="model-0-area-0"] [data-item="5"]')).toBeFocused();
  await expect(page.getByRole("status").filter({ hasText: "Showing 7 of 7" })).toBeAttached();
});
