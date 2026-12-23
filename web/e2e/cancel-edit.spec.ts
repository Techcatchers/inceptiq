// The CR header's Stop, Edit and full request (ADR 0008 §6),
// against mocked API routes typed from the contract (PRD 12 §9): every one of the design's 11
// states, the failed run, and the view-only person's, each with axe at 0 violations at 1440, 880 and 390
// and no overflow on the phone; a 3,000-character request read in full at 390; and the Stop → confirm
// → Edit → Save and run path by keyboard. SHOTS_DIR saves a full-page screenshot of each.
import { expect, test, type Page } from "@playwright/test";
import { crWorld, mockRequests, type CrWorld } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const CR = "/requests/?cr=CR-1042";
const KENJI = "kenji.watanabe";
const LONG =
  "This is a test flow to see what we can get from models. Read the IQ Comp Plan and IQ Forecast models, list the modules and line items that feed commission expense, and say which of them a change to the commission rate would touch. Look at the Forecast Models Cash flow fields specifically for better understanding.";
const EDITED =
  "Read the IQ Forecast model and list the Cash flow line items that feed commission expense, with the module each comes from. Don't change any model; this is only to understand them.";
const stopped: Partial<CrWorld> = {
  logiq: "cancelled",
  text: LONG,
  startedAt: "2026-11-14T17:04:08Z",
  cancelledAt: "2026-11-14T17:05:06Z",
};
const lockedCancel: Partial<CrWorld> = {
  logiq: "cancelled",
  stoppedStage: "explore",
  locked: true,
  stage: "decided",
  startedAt: "2026-11-14T11:38:53Z",
  cancelledAt: "2026-11-14T11:40:05Z",
};

async function edit(page: Page, text = EDITED) {
  await page.getByRole("button", { name: "Edit request" }).click();
  await page.getByRole("textbox", { name: "Request" }).fill(text);
}
const save = (page: Page) => page.getByRole("button", { name: "Save and run" }).click();

interface Shot {
  name: string;
  world: Partial<CrWorld>;
  ready: string;
  act?: (page: Page) => Promise<void>;
}

const SHOTS: Shot[] = [
  {
    name: "run",
    world: { logiq: "understand", text: LONG },
    ready: "LOGIQ is reading the request",
  },
  { name: "explore", world: { logiq: "explore", text: LONG }, ready: "LOGIQ is reading the code" },
  {
    name: "confirm",
    world: { logiq: "understand", text: LONG },
    ready: "Work so far is kept; nothing more is spent.",
    act: (page) => page.getByRole("button", { name: "Stop LOGIQ" }).click(),
  },
  {
    name: "stopping",
    world: { logiq: "understand", text: LONG, holdCancel: true },
    ready: "LOGIQ is stopping",
    act: async (page) => {
      await page.getByRole("button", { name: "Stop LOGIQ" }).click();
      await page.getByRole("button", { name: "Stop now" }).click();
    },
  },
  { name: "cancelled", world: stopped, ready: "Run again as written" },
  {
    name: "editing",
    world: stopped,
    ready: "You're editing the request above",
    act: (page) => edit(page),
  },
  {
    name: "saving",
    world: stopped,
    ready: "Saving…",
    act: async (page) => {
      // The save never answers, so the state holds still.
      await page.route("**/api/crs/CR-1042", (route) =>
        route.request().method() === "PATCH" ? undefined : route.fallback(),
      );
      await edit(page);
      await save(page);
    },
  },
  {
    name: "error",
    world: { ...stopped, failEdit: 0 },
    ready: "Not saved: INCEPTIQ couldn't be reached",
    act: async (page) => {
      await edit(page);
      await save(page);
    },
  },
  {
    name: "rerun",
    world: stopped,
    ready: "LOGIQ is reading the edited request",
    act: async (page) => {
      await edit(page);
      await save(page);
    },
  },
  {
    name: "locked",
    world: { stage: "decided", impact: "done", locked: true },
    ready: "Read-only since approvals were requested",
  },
  { name: "lockedcancel", world: lockedCancel, ready: "LOGIQ stopped reading the code" },
  { name: "failed", world: { logiq: "failed", text: LONG }, ready: "LOGIQ didn't finish" },
  {
    name: "kenji-run",
    world: { logiq: "understand", text: LONG, user: KENJI },
    ready: "LOGIQ is reading the request",
  },
  {
    name: "kenji-cancelled",
    world: { ...stopped, user: KENJI },
    ready: "Nothing is waiting for you",
  },
  {
    name: "kenji-lockedcancel",
    world: { ...lockedCancel, user: KENJI },
    ready: "Impact shows what was read before it stopped",
  },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

async function noOverflow(page: Page) {
  const overflows = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflows, "overflows horizontally").toBe(false);
}

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockRequests(page, crWorld(shot.world));
      await page.goto(CR);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      if (shot.act) await shot.act(page);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      // The tab bar's indicator and scroll shadow animate when the header's height changes.
      // Spinners loop and the scroll shadow follows the scroll, so wait for the rest only.
      await page.waitForFunction(() =>
        document
          .getAnimations()
          .every(
            (a) =>
              !(a.timeline instanceof DocumentTimeline) ||
              a.effect?.getTiming().iterations === Infinity,
          ),
      );
      await noAxeViolations(page);
      if (size.width < 400) await noOverflow(page);
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/ce-${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

test("view-only people get the state and never a control", async ({ page }) => {
  await mockRequests(page, crWorld({ ...lockedCancel, user: KENJI }));
  await page.goto(CR);
  await expect(page.getByText("Impact shows what was read before it stopped")).toBeVisible();
  const header = page.locator("header", { hasText: "CR-1042" });
  await expect(header.getByRole("button")).toHaveCount(0);
  await expect(page.getByText(/Read-only since/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Run again as written" })).toHaveCount(0);
});

test("a 3,000-character request is clamped, then read in full on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const words = "Credits posted after the payout date reduce the next payout; ";
  const text = words
    .repeat(Math.ceil(3_000 / words.length))
    .slice(0, 3_000)
    .trim();
  await mockRequests(page, crWorld({ ...stopped, text: `Pay 8% on net value. ${text}` }));
  await page.goto(CR);
  const quote = page.getByRole("figure", { name: /The request/ }).locator("blockquote");
  const clamped = await quote.evaluate((el) => el.clientHeight);
  await page.getByRole("button", { name: "Show all" }).click();
  await expect(page.getByRole("button", { name: "Show less" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  const full = await quote.evaluate((el) => ({ h: el.clientHeight, s: el.scrollHeight }));
  expect(full.h).toBeGreaterThan(clamped * 10);
  expect(full.s).toBe(full.h);
  await noOverflow(page);
  await noAxeViolations(page);
});

test("Stop → confirm → Edit → Save and run, by keyboard", async ({ page }) => {
  const world = crWorld({ logiq: "understand", text: LONG });
  await mockRequests(page, world);
  await page.goto(CR);
  const stop = page.getByRole("button", { name: "Stop LOGIQ" });
  await expect(stop).toBeVisible();
  await stop.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Stop now" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(stop).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter"); // Stop now
  const cancelled = page.locator("#cr-run-card", { hasText: "LOGIQ stopped" });
  await expect(cancelled).toBeFocused();
  await expect(page.getByRole("status").filter({ hasText: "LOGIQ stopped." })).toHaveCount(1);
  // Back up to Edit request, the status row's primary.
  const editButton = page.getByRole("button", { name: "Edit request" });
  for (
    let i = 0;
    i < 25 && !(await editButton.evaluate((el) => el === document.activeElement));
    i++
  )
    await page.keyboard.press("Shift+Tab");
  await expect(editButton).toBeFocused();
  await page.keyboard.press("Enter");
  const field = page.getByRole("textbox", { name: "Request" });
  await expect(field).toBeFocused();
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.insertText(EDITED);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Save and run" })).toBeFocused();
  await page.keyboard.press("Enter");
  const running = page.locator("#cr-run-card", { hasText: "LOGIQ is reading the edited request" });
  await expect(running).toBeFocused();
  // The title is the new first sentence (at most 120 characters).
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    /^Read the IQ Forecast model and list the Cash flow line items/,
  );
  expect(world.edits?.[0]?.from).toBe(LONG);
  await noAxeViolations(page);
});
