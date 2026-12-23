// Simulate on a two-run row (ADR 0012 §12),
// for CR-1061 against mocked API routes (test/simulate-two-runs.ts): every state with axe
// at 0 at 1440, 880 and 390 and no horizontal overflow on the phone, then Combined's acceptance items:
// the default view and its headline, no vendor or model name in a run chip, the picks, the close call
// and Answer D3, the union's case tags, the differ toggle, the section bar, one card per system, the
// change first, the 72rem width, Approve waiting for D3, and an old k = 3 row with no view switch.
// Evaluation's are in simulate-evaluation.spec.ts. SHOTS_DIR saves a full-page screenshot per state.
import { expect, test } from "@playwright/test";
import type { SimWorld } from "./fixtures/approve";
import { openTwo } from "./fixtures/two-runs";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const URL = "/requests/?cr=CR-1061&tab=simulate";
const HEADLINE = "Two runs · agree on 15 of 18 results · 1 close call, asked";
const DENY = ["Claude", "Gemini", "Opus", "Sonnet"];

const SHOTS: { name: string; url: string; world: Partial<SimWorld>; ready: string }[] = [
  { name: "c1-combined", url: URL, world: {}, ready: HEADLINE },
  {
    name: "c1-combined-open",
    url: `${URL}&code=erp&sandbox=erp`,
    world: {},
    ready: "Code patch",
  },
  { name: "c2-evaluation", url: `${URL}&view=evaluation`, world: {}, ready: "Overall: Run 2" },
  {
    name: "c3-refused",
    url: URL,
    world: { twoRun: "refused" },
    ready: "ERPNext from one run",
  },
  {
    name: "c3-refused-evaluation",
    url: `${URL}&view=evaluation`,
    world: { twoRun: "refused" },
    ready: "Not scored: only one run passed the checks for ERPNext.",
  },
  {
    name: "c4-one-run",
    url: URL,
    world: { twoRun: "one" },
    ready: "One run, not cross-checked · Run 2 didn't finish",
  },
  {
    name: "c4-one-run-evaluation",
    url: `${URL}&view=evaluation`,
    world: { twoRun: "one" },
    ready: "Nothing to score: only Run 1 passed.",
  },
  {
    name: "c5-no-evaluation",
    url: URL,
    world: { twoRun: "noeval" },
    ready: "The evaluator's scoring didn't come back.",
  },
  {
    name: "c5-no-evaluation-evaluation",
    url: `${URL}&view=evaluation`,
    world: { twoRun: "noeval" },
    ready: "Not scored",
  },
  { name: "c6-stale", url: URL, world: { state: "error" }, ready: "from the last finished run" },
  { name: "c7-running", url: URL, world: { state: "running" }, ready: "PROTOLAB is simulating" },
  {
    name: "c9-answered",
    url: URL,
    world: { twoRun: "answered" },
    ready: "Run 2 · Sofia Lindqvist chose · D3",
  },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await openTwo(page, shot.url, shot.world);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      await noAxeViolations(page);
      if (size.width < 400) {
        const over = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(over, `${shot.name} overflows at ${size.label}`).toBe(false);
      }
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

test("Combined is the default, its headline is the matrix's, and no run chip names a vendor", async ({
  page,
}) => {
  await openTwo(page, URL);
  await expect(page.getByRole("heading", { name: HEADLINE })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Combined" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page).not.toHaveURL(/view=/);
  const chips = page.getByRole("list", { name: "The runs" }).getByRole("listitem");
  await expect(chips).toHaveCount(2);
  for (const text of await chips.allTextContents())
    for (const name of DENY)
      expect(text, "a run chip names no vendor or model").not.toContain(name);
  await expect(chips.first()).toContainText("Run 1workhorse· picked for nothing yet");
  await expect(chips.nth(1)).toContainText("Run 2crosscheck· picked for ERPNext");
});

test("each system is a card with Picked, Today, After and Change, from its picked run", async ({
  page,
}) => {
  await openTwo(page, URL);
  const systems = page.getByRole("region", { name: /^Systems/ });
  const cards = systems.getByRole("article");
  await expect(cards).toHaveCount(2);
  const erp = cards.filter({ has: page.getByRole("heading", { name: "ERPNext" }) });
  await expect(erp).toContainText("Run 2 · higher on logic, params and edge cases");
  await expect(erp).toContainText("scored 11.5 to 7, of 12");
  await expect(erp.getByRole("heading", { name: "Picked", level: 5 })).toBeVisible();
  await expect(erp.getByRole("heading", { name: "Change", level: 5 })).toBeVisible();
  await expect(erp.getByText("Today", { exact: true })).toBeVisible();
  await expect(erp.getByText("Runs differ on 1 case")).toBeVisible();
  const plan = cards.filter({ has: page.getByRole("heading", { name: "IQ Revenue Plan" }) });
  await expect(plan).toContainText("Nothing yet");
  await expect(plan.getByRole("link", { name: "Close call · asked as D3" })).toBeVisible();
});

test("the close call shows both readings, and Answer D3 goes to For you", async ({ page }) => {
  await openTwo(page, URL);
  const calls = page.getByRole("region", { name: /^Close calls/ });
  const card = calls.getByRole("article");
  await expect(card).toHaveCount(1);
  await expect(card.getByRole("region", { name: "Run 1's reading" })).toContainText("S11");
  await expect(card.getByRole("region", { name: "Run 2's reading" })).toContainText(
    "the higher score",
  );
  await expect(card).toContainText(
    "Does the loyalty discount come off before or after the volume discount?",
  );
  await expect(card.getByRole("region", { name: "Run 1's reading" })).toContainText(
    "Takes the loyalty discount before the volume discount.",
  );
  await expect(card).toContainText("the flow, the trace and the change follow Run 2");
  await expect(card.getByRole("link", { name: "Answer D3" })).toHaveAttribute("href", /tab=foryou/);
});

test("an answered close call names who chose, and its card leaves Close calls", async ({
  page,
}) => {
  await openTwo(page, URL, { twoRun: "answered" });
  await expect(
    page.getByRole("heading", {
      name: "Two runs · agree on 15 of 18 results · the evaluator picked Run 2 for ERPNext",
    }),
  ).toBeVisible();
  await expect(page.getByText("Run 2 · Sofia Lindqvist chose · D3")).toBeVisible();
  await expect(page.getByRole("region", { name: /^Close calls/ })).toHaveCount(0);
});

test("the code picker opens on the run whose lines show", async ({ page }) => {
  await openTwo(page, `${URL}&sandbox=erp&pane=code`);
  const picker = page.getByLabel("Run, for ERPNext's sandbox code");
  await expect(picker.locator("option:checked")).toHaveText("Run 2 · crosscheck · picked");
  await openTwo(page, `${URL}&sandbox=ana&pane=code`);
  await expect(
    page.getByLabel("Run, for IQ Revenue Plan's sandbox code").locator("option:checked"),
  ).toHaveText("Run 2 · crosscheck · until D3");
});

test("both runs' cases are marked, and a duplicate stays out of Combined", async ({ page }) => {
  await openTwo(page, URL);
  const table = page.getByRole("table", { name: /^Scenarios/ });
  await expect(table.getByRole("row", { name: /S1 · / })).toContainText("Run 1's case");
  await expect(table.getByRole("row", { name: /R2-01 · / })).toContainText("Run 2's case");
  await expect(table.getByRole("row", { name: /R2-01 · / })).toContainText("Generated");
  await expect(table.getByRole("row", { name: /R2-03 · / })).toHaveCount(0);
  await expect(page.getByText("One more case repeated another")).toBeVisible();
});

test("Show Run 1's figure reveals the other run's, and flips aria-expanded", async ({ page }) => {
  await openTwo(page, URL);
  const toggle = page.getByRole("button", { name: "Show Run 1's figure" });
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await toggle.click();
  const hide = page.getByRole("button", { name: "Hide Run 1's figure" });
  await expect(hide).toHaveAttribute("aria-expanded", "true");
  // Only the second output, the discount, differs on S7: it's the one shown, by name.
  const panel = page.locator(`[id="${(await hide.getAttribute("aria-controls")) ?? ""}"]`);
  await expect(panel).toHaveText("Run 1: Discount $680.00");
});

test("the section bar lists Combined's sections, and a jump focuses the heading under it", async ({
  page,
}) => {
  await openTwo(page, URL);
  const nav = page.getByRole("navigation", { name: "Sections on this view" });
  await expect(nav.getByRole("link")).toHaveText([
    "Summary",
    "Systems3",
    "Close calls1",
    "Flow",
    "Scenarios8",
    "Try",
    "Approve",
  ]);
  await nav.getByRole("link", { name: /^Scenarios/ }).click();
  const heading = page.getByRole("heading", { name: /^Scenarios/, level: 3 });
  await expect(heading).toBeFocused();
  await expect(page).toHaveURL(/#s-scenarios$/);
  await expect(nav.getByRole("link", { name: /^Scenarios/ })).toHaveAttribute(
    "aria-current",
    "true",
  );
  const top = await heading.evaluate((el) => el.getBoundingClientRect().top);
  expect(top).toBeGreaterThan(60);
  expect(top).toBeLessThan(130);
});

test("at 390 the section bar scrolls sideways and the page doesn't", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openTwo(page, URL);
  const bar = page.getByRole("navigation", { name: "Sections on this view" }).locator("..");
  const [scroll, client] = await bar.evaluate((el) => [el.scrollWidth, el.clientWidth]);
  expect(scroll).toBeGreaterThan(client);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test("View code opens the change itself, and View sandbox code opens on Cited source", async ({
  page,
}) => {
  await openTwo(page, URL, { user: "lena.brandt" });
  const erp = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: "ERPNext" }) });
  await erp.getByRole("button", { name: "View code" }).click();
  await expect(erp.getByRole("button", { name: "View code" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  await expect(erp.getByRole("tab")).toHaveCount(0);
  await erp.getByRole("button", { name: "View sandbox code" }).click();
  await expect(erp.getByRole("tab", { name: "Cited source" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(erp.getByRole("tab", { name: "Sandbox code" })).toHaveAttribute(
    "aria-selected",
    "false",
  );
});

test("at 1440 the content is 72rem, centred on the header's axis", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openTwo(page, URL);
  await expect(page.getByRole("heading", { name: HEADLINE })).toBeVisible();
  const box = await page.getByRole("region", { name: /^Systems/ }).boundingBox();
  expect(box?.width).toBeCloseTo(1152, 0);
  expect((box?.x ?? 0) * 2 + (box?.width ?? 0)).toBeCloseTo(1440, 0);
});

test("Approve waits for D3 while the close call is open", async ({ page }) => {
  await openTwo(page, URL);
  const approve = page.getByRole("region", { name: "Approve the behaviour" });
  await expect(approve.getByText("Approve waits for D3.")).toBeVisible();
  await expect(approve.getByRole("button", { name: "Approve the behaviour" })).toBeDisabled();
});

test("an old k = 3 row renders as before, with no view switch", async ({ page }) => {
  await openTwo(page, URL, { twoRun: undefined });
  await expect(page.getByRole("heading", { name: /^PROTOLAB ran 3 times/ })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Combined" })).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Sections on this view" })).toHaveCount(0);
});

test("the running state hides the section bar", async ({ page }) => {
  await openTwo(page, URL, { state: "running" });
  await expect(page.getByRole("heading", { name: "PROTOLAB is simulating" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Combined" })).toHaveCount(0);
});

for (const [label, width] of [
  ["1440", 1440],
  ["880", 880],
  ["390", 390],
] as const) {
  test(`at ${label} the Scenarios table fits its card, on one grid`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await openTwo(page, URL);
    const table = page.getByRole("table", { name: /^Scenarios/ });
    await expect(table.getByRole("row", { name: /S11 · / })).toBeVisible();
    const fit = await table.evaluate((t) => {
      const scroller = t.parentElement;
      const card = t.closest(".shadow-raised") ?? scroller;
      const right = card?.getBoundingClientRect().right ?? 0;
      const rows = [...t.querySelectorAll(":scope > tbody > tr")].filter(
        (r) => r.children.length > 1,
      );
      return {
        scroll: scroller?.scrollWidth ?? 0,
        client: scroller?.clientWidth ?? 0,
        overflow: rows.flatMap((r) =>
          [...r.children].filter((c) => c.getBoundingClientRect().right > right + 0.5),
        ).length,
        // Each column's left edge, per row: one value per column when the rows share a grid.
        lefts: [0, 1, 2, 3, 4].map(
          (i) =>
            new Set(rows.map((r) => Math.round(r.children[i]?.getBoundingClientRect().left ?? -1)))
              .size,
        ),
      };
    });
    expect(fit.scroll, "no sideways scroll").toBeLessThanOrEqual(fit.client);
    expect(fit.overflow, "every cell inside the card").toBe(0);
    // At 390 the rows stack into blocks, so the columns are checked above 40rem.
    if (width > 640) expect(fit.lefts).toEqual([1, 1, 1, 1, 1]);
  });
}
