// Impact's areas (ADR 0016 §3, the approved impact-areas design) for CR-1042, against
// mocked API routes typed from the contract (PRD 12 §9). Every state at 1440, 880 and 390 with axe at
// 0 and every area and the hits open, no sideways scroll on the phone; then PRD 12 §13's measured
// edges (the state mark at one x down area rows, function rows and word hits; a row with no note or no
// cited lines moves nothing; the ledger's figures on one right edge), no shift from loading to done,
// the keyboard, and never a code question when nothing links. SHOTS_DIR saves every state.
import { expect, test, type Page } from "@playwright/test";
import { impactOut, type ImpactView } from "../test/cr1042-impact";
import type { S } from "../test/fixtures";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const IMPACT = "/requests/?cr=CR-1042&tab=impact";
const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

/** Serve get_cr_impact as `view` on every read (no polling onwards), changed by `edit`. */
async function pin(page: Page, view: ImpactView, edit = (o: S["ImpactOut"]) => o) {
  await page.route("**/api/crs/*/impact", (route) =>
    route.fulfill({ contentType: "application/json", body: JSON.stringify(edit(impactOut(view))) }),
  );
}

async function show(page: Page, view: ImpactView, hold?: "hang") {
  await mockRequests(page, crWorld({ stage: "decided", impact: view }));
  if (hold) await page.route("**/api/crs/*/impact", () => undefined);
  else await pin(page, view);
  await page.goto(IMPACT);
}

/** Open every area's code (and What it touches inside it) and every Show more. */
async function openAll(page: Page) {
  const panel = page.getByRole("tabpanel");
  // Each press renames its button "Hide the code", so always take the first one left.
  const closed = panel.getByRole("button", { name: /^Show the code/ });
  while ((await closed.count()) > 0) await closed.first().click();
  for (const b of await panel.getByRole("button", { name: /^What it touches/ }).all()) {
    if (await b.isVisible()) await b.click();
  }
  // Last first: the hits' Show more goes once pressed, which would shift the ones after it.
  for (const more of (await panel.getByRole("button", { name: /^Show \d+ more$/ }).all()).reverse())
    await more.click();
  await page.waitForFunction(
    () =>
      document.querySelector('[role="tabpanel"]')?.getAnimations({ subtree: true }).length === 0,
  );
}

const SHOTS: { name: string; view: ImpactView; ready: string; open?: boolean; hold?: "hang" }[] = [
  { name: "i1-done", view: "areas", ready: "3 areas likely change and 1 doesn't change." },
  { name: "i1-done-open", view: "areas", ready: "3 areas likely change", open: true },
  { name: "i2-loading", view: "areas", ready: "Impact", hold: "hang" },
  { name: "i3-linking", view: "linking", ready: "LOGIQ is linking your words to the code" },
  { name: "i4-reading", view: "areas_reading", ready: "and is reading the code behind them" },
  { name: "i5-failed", view: "areas_failed", ready: "LOGIQ didn't finish reading" },
  { name: "i6-no-words", view: "no_words", ready: "None of your words is in the code", open: true },
  { name: "i7-not-linked", view: "not_linked", ready: "Couldn't link this to the connected code" },
  { name: "i7-not-linked-open", view: "not_linked", ready: "Couldn't link this", open: true },
  { name: "i8-text-only", view: "text_only", ready: "so it searched with them as written." },
];

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await show(page, shot.view, shot.hold);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.hold)
        await expect(page.getByRole("tabpanel").locator(".skeleton")).not.toHaveCount(0);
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

/** The left x of every visible state mark on the tab, by where it sits. */
const markXs = (page: Page) =>
  page.locator("[role=tabpanel] [data-state-mark]").evaluateAll((marks) =>
    marks
      .filter((m) => m.getClientRects().length > 0)
      .map((m) => ({
        x: Math.round(m.getBoundingClientRect().left),
        where: m.closest("[data-hit]") ? "hit" : m.closest("[id$=-code]") ? "function" : "area",
      })),
  );

for (const size of WIDTHS) {
  test(`edges at ${size.label}: one state column, rows with gaps move nothing, figures on one edge`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await mockRequests(page, crWorld({ stage: "decided", impact: "areas" }));
    // An area with no note, beside ones with: its mark still starts at the same x.
    await pin(page, "areas", (o) => ({
      ...o,
      areas: o.areas.map((a, i) => (i === 1 ? { ...a, why: "", state: "not_read" as const } : a)),
    }));
    await page.goto(IMPACT);
    await expect(page.getByText(/areas? likely change/)).toBeVisible();
    await openAll(page);
    const marks = await markXs(page);
    expect(new Set(marks.map((m) => m.where))).toEqual(new Set(["area", "function", "hit"]));
    // _legacy_basis has no cited lines and no note; calculate_contribution has both.
    expect(new Set(marks.map((m) => m.x)).size, JSON.stringify(marks)).toBe(1);
    // The phone: the mark drops under the label, onto the rows' text edge.
    if (size.width < 400) {
      const text = await page
        .locator("[data-area] h3")
        .first()
        .evaluate((h) => Math.round(h.getBoundingClientRect().left));
      expect(marks[0]?.x).toBe(text);
    }
    const rights = await page
      .locator("dd[data-figure]")
      .evaluateAll((dds) => dds.map((d) => Math.round(d.getBoundingClientRect().right)));
    expect(rights).toHaveLength(6);
    expect(new Set(rights).size).toBe(1);
  });
}

test("no shift: loading, linking, reading and done keep the cards' order, x and width", async ({
  page,
}) => {
  let held = true;
  let view: ImpactView = "linking";
  await mockRequests(page, crWorld({ stage: "decided", impact: "linking" }));
  await page.route("**/api/crs/*/impact", async (route) => {
    if (held) return; // loading
    await route.fulfill({ contentType: "application/json", body: JSON.stringify(impactOut(view)) });
  });
  const frame = () =>
    page.evaluate(() => {
      const box = (e: Element | null) => {
        const r = e?.getBoundingClientRect();
        return r ? [Math.round(r.left), Math.round(r.width)] : null;
      };
      const cards = [...document.querySelectorAll("[role=tabpanel] .shadow-raised")];
      return {
        h1: box(document.querySelector("h1")),
        tabs: box(document.querySelector("[role=tablist]")),
        first: box(cards[0] ?? null),
        second: box(cards[1] ?? null),
      };
    });
  await page.goto(IMPACT);
  await expect(page.getByRole("tabpanel").locator(".skeleton").first()).toBeVisible();
  // The skeleton can paint before the CR's header: measure once the title is there too.
  await expect(page.locator("h1")).toBeVisible();
  const loading = await frame();
  held = false;
  const titles = async () =>
    page.getByRole("tabpanel").getByRole("heading", { level: 2 }).allTextContents();
  const states: Record<string, Awaited<ReturnType<typeof frame>>> = { loading };
  for (const [v, ready] of [
    ["linking", "LOGIQ is linking your words to the code"],
    ["areas_reading", "and is reading the code behind them"],
    ["areas", "3 areas likely change"],
  ] as const) {
    view = v;
    await page.reload();
    await expect(page.getByText(ready)).toBeVisible();
    states[v] = await frame();
    expect((await titles()).slice(0, 2)).toEqual([
      "What changes behind the scenes",
      "How much of a change",
    ]);
  }
  for (const s of Object.values(states)) expect(s).toEqual(loading);
});

test("keyboard: Tab walks the toggles in order, Enter and Space toggle in place, Show more moves focus", async ({
  page,
}) => {
  await show(page, "areas");
  const toggles = page.getByRole("button", { name: /^Show the code for/ });
  await expect(toggles).toHaveCount(4);
  await toggles.first().focus();
  const names: string[] = [];
  for (let i = 0; i < 4; i++) {
    names.push((await page.evaluate(() => document.activeElement?.textContent)) ?? "");
    if (i < 3) {
      // Tab past the closed code: the next stop is the next area's toggle.
      await page.keyboard.press("Tab");
    }
  }
  expect(names.map((n) => n.replace(/ for .*/, ""))).toEqual(Array(4).fill("Show the code"));
  const first = toggles.first();
  await first.focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("button", { name: /^Hide the code for Which invoice/ }),
  ).toBeFocused();
  await page.keyboard.press("Space");
  await expect(
    page.getByRole("button", { name: /^Show the code for Which invoice/ }),
  ).toBeFocused();
  await expect(
    page.getByRole("button", { name: /^Show the code for Which invoice/ }),
  ).toHaveAttribute("aria-expanded", "false");
  const more = page.getByRole("button", { name: "Show 1 more" });
  await more.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator('[data-hit="3"]')).toBeFocused();
  await expect(page.getByRole("status").filter({ hasText: "Showing 4 of 4" })).toBeAttached();
});

test("couldn't link: never a code question, on Impact or For you", async ({ page }) => {
  await show(page, "not_linked");
  await expect(
    page.getByRole("heading", { name: "Couldn't link this to the connected code" }),
  ).toBeVisible();
  const words = /where in the code/i;
  await expect(page.getByText(words)).toHaveCount(0);
  await expect(page.getByRole("tabpanel")).not.toContainText("@");
  const forYou = page.getByRole("tab", { name: /For you/ });
  await forYou.click();
  // Wait for For you's own panel: axe mid-switch sees the tab's aria-controls before it mounts.
  await expect(forYou).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tabpanel", { name: /For you/ })).toBeVisible();
  await expect(page.getByText(words)).toHaveCount(0);
  await expect(page.getByRole("radiogroup")).toHaveCount(0);
  await noAxeViolations(page);
});
