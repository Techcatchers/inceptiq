// The Timeline, against mocked API routes (PRD
// 12 §9) and the design's scenes (test/timeline-scenes.ts): an admin's, collapsed and with its
// steps opened by keyboard; a business user's, with no cost; a request waiting on people and
// through sign-off; an untimed step, which draws no call; a failure; a running simulation; and the
// loading, empty and error states. Each at 1440, 880 and 390 with axe at 0, nothing scrolling
// sideways and every row's columns on one x. One call opens to its input and output by keyboard and
// closes back onto its name. SHOTS_DIR saves a full-page screenshot of each.
import { expect, test, type Page } from "@playwright/test";
import { NOW, type Scene } from "../test/timeline-scenes";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";
import { must } from "../test/timeline-build";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const TIMELINE = "/requests/?cr=CR-1042&tab=timeline";
// Under a 34rem card the time drops to its own line and its "·" is hidden, so it's optional.
const SIM54 = /^PROTOLAB didn't finish( ·)? 11 minutes 34 seconds/;
const SIM53 = /^PROTOLAB simulated( ·)? 13 minutes 24 seconds/;
const SIM47 = /^PROTOLAB simulated( ·)? 27 minutes 13 seconds/;

interface Shot {
  name: string;
  timeline: Scene | "fail" | "held";
  user?: string;
  ready?: string;
  act?: (page: Page) => Promise<void>;
}

/** Press a step's line by keyboard, and check it says it opened. */
async function open(page: Page, name: RegExp) {
  const step = page.getByRole("button", { name });
  await step.focus();
  await page.keyboard.press("Enter");
  await expect(step).toHaveAttribute("aria-expanded", "true");
}

async function showAll(page: Page) {
  await page.getByRole("button", { name: /earlier events/ }).click();
  // The first row it revealed takes focus.
  await expect(page.locator("ol li:focus")).toHaveCount(1);
}

/** Disclosures fade open: check contrast once they have finished. */
const still = (page: Page) =>
  page.waitForFunction(
    () =>
      document.querySelector('[role="tabpanel"]')?.getAnimations({ subtree: true }).length === 0,
  );

const SHOTS: Shot[] = [
  { name: "01-admin", timeline: "failed" },
  {
    name: "02-admin-open",
    timeline: "failed",
    act: async (page) => {
      await open(page, SIM54);
      await open(page, SIM53);
      await expect(page.getByRole("list", { name: "Calls for PROTOLAB simulated" })).toBeVisible();
      await still(page);
    },
  },
  {
    name: "03-admin-running",
    timeline: "running",
    act: async (page) => {
      // PROTOLAB records its calls only when it finishes: running, never "queued", nothing to open.
      const item = page.locator("li", { hasText: "PROTOLAB is simulating" });
      await expect(
        item.getByText("Running · any calls are recorded when it finishes"),
      ).toBeVisible();
      await expect(page.getByText(/queued|no model called/i)).toHaveCount(0);
      await expect(item.getByRole("button")).toHaveCount(0);
      await expect(item.getByRole("table")).toHaveCount(0);
    },
  },
  { name: "04-business", timeline: "failed", user: "lena.brandt" },
  { name: "05-wait", timeline: "waits", act: showAll },
  {
    name: "06-untimed",
    timeline: "waits",
    act: async (page) => {
      await showAll(page);
      await open(page, SIM47);
      const item = page.locator("li", { has: page.getByRole("button", { name: SIM47 }) });
      await expect(item.getByText("not recorded")).toHaveCount(3);
      // Never drawn: no calls list and no bar, whatever ends its calls carry.
      await expect(item.getByRole("list", { name: /^Calls for/ })).toHaveCount(0);
      await expect(item.locator("span[style*='left']")).toHaveCount(0);
      await still(page);
    },
  },
  {
    name: "07-closed",
    timeline: "closed",
    act: async (page) => {
      // Approved for development: the clock stopped, so the totals say Took.
      await expect(page.getByText("Took", { exact: true })).toBeVisible();
    },
  },
  { name: "08-loading", timeline: "held", ready: "skeleton" },
  { name: "09-empty", timeline: "empty", ready: "Nothing has happened on this request yet." },
  { name: "10-error", timeline: "fail", ready: "The timeline didn't load" },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

/** Every row's mark, words and stage time start (or end) at one x. */
async function edgesShared(page: Page) {
  const edges = await page.evaluate(() => {
    const items = [...document.querySelectorAll('ol[aria-label="Events, newest first"] > li')];
    const x = (el: Element | null | undefined, side: "left" | "right" = "left") =>
      el ? Math.round(el.getBoundingClientRect()[side]) : null;
    return items.map((li) => ({
      who: x(li.children[1]),
      what: x(li.children[2]),
      stage: x(li.children[3], "right"),
    }));
  });
  const one = (key: "who" | "what" | "stage") =>
    new Set(edges.map((e) => e[key]).filter((v) => v !== null)).size;
  expect(one("who"), "every row's mark at one x").toBe(1);
  expect(one("what"), "every row's words at one x").toBe(1);
  expect(one("stage"), "every stage time ends at one x").toBeLessThanOrEqual(1);
}

async function go(page: Page, shot: Shot, size: (typeof WIDTHS)[number]) {
  await page.setViewportSize({ width: size.width, height: size.height });
  await mockRequests(
    page,
    crWorld({ timeline: shot.timeline, user: shot.user ?? "sofia.lindqvist" }),
  );
  await page.clock.setFixedTime(new Date(NOW));
  await page.goto(TIMELINE);
  const panel = page.getByRole("tabpanel");
  if (shot.ready === "skeleton")
    await expect(panel.locator("[aria-hidden='true'] li")).toHaveCount(5);
  else if (shot.ready) await expect(panel.getByText(shot.ready)).toBeVisible();
  else await expect(page.getByRole("list", { name: "Events, newest first" })).toBeVisible();
}

async function checked(page: Page, label: string, name: string) {
  await noAxeViolations(page);
  if (label === "390") {
    const overflows = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(overflows, `overflows horizontally at ${label}`).toBe(false);
  }
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/${name}-${label}.png`, fullPage: true });
}

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await go(page, shot, size);
      if (shot.act) await shot.act(page);
      if (!shot.ready) await edgesShared(page);
      if (shot.user)
        await expect(page.getByRole("tabpanel").getByText(/\$|est\.|model cost/i)).toHaveCount(0);
      await checked(page, size.label, shot.name);
    });
  }
}

for (const size of [must(WIDTHS[0]), must(WIDTHS[2])]) {
  test(`11-call at ${size.label}: opens by keyboard, traps focus and closes back onto its name`, async ({
    page,
  }) => {
    await go(page, { name: "11-call", timeline: "failed" }, size);
    await open(page, SIM53);
    const call = page.getByRole("button", {
      name: "Run 1 · logic, workhorse: view input and output",
    });
    await call.first().focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: "Run 1 · logic, workhorse" });
    await expect(dialog.getByRole("heading", { name: "What it returned" })).toBeVisible();
    await expect(dialog.getByText(/net_of_credits = True/)).toBeVisible();
    await page.keyboard.press("Tab");
    await expect(dialog.locator(":focus")).toHaveCount(1); // focus stays inside
    await still(page);
    await checked(page, size.label, "11-call");
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(call.first()).toBeFocused();
  });
}

// A param can hold a sentence (a decision's words): the Value column wraps inside itself, never runs
// over Source or pushes the table sideways (CR-1073's frame, 25 Nov).
for (const size of [must(WIDTHS[0]), must(WIDTHS[2])]) {
  test(`12-call-params at ${size.label}: a long text value wraps inside its own column`, async ({
    page,
  }) => {
    await go(page, { name: "12-call-params", timeline: "failed" }, size);
    await open(page, SIM53);
    await page
      .getByRole("button", { name: "Run 1 · frame, crosscheck: view input and output" })
      .first()
      .click();
    const dialog = page.getByRole("dialog", { name: "Run 1 · frame, crosscheck" });
    const table = dialog.getByRole("table", { name: "The frame's params" });
    await expect(table).toBeVisible();
    await still(page);
    const row = table.getByRole("row").filter({ hasText: "fallback_page_lookup" });
    const [name, value, source] = await Promise.all(
      [0, 1, 2].map((i) =>
        row
          .getByRole("cell")
          .nth(i)
          .evaluate((el) => {
            const r = el.getBoundingClientRect();
            const range = document.createRange();
            range.selectNodeContents(el);
            const t = range.getBoundingClientRect();
            return { left: r.left, right: r.right, textLeft: t.left, textRight: t.right };
          }),
      ),
    );
    for (const cell of [must(name), must(value), must(source)]) {
      expect(cell.textLeft).toBeGreaterThanOrEqual(cell.left - 1);
      expect(cell.textRight).toBeLessThanOrEqual(cell.right + 1);
    }
    const scroll = await table.evaluate((el) => {
      const box = el.closest(".group\\/table") ?? el.parentElement;
      return box ? box.scrollWidth - box.clientWidth : 0;
    });
    expect(scroll).toBeLessThanOrEqual(1);
    await checked(page, size.label, "12-call-params");
  });
}
