// The generic Simulate tab (the generic-simulate design; ADR 0012 §9) for CR-1061, on the
// CR page's Simulate tab, against mocked API routes typed from the schema (PRD 12 §9). Every state
// with axe at 0 violations at 1440, 880 and 390 and no horizontal overflow, then the keyboard paths:
// the stage's Re-run, its confirm and Esc; the didn't-hold card's Run again; Keep, then the re-run
// takes focus; Keep in sign-off and Esc; a system's change and its View sandbox code, opening on
// Cited source, then Sandbox code, for an editor. How the change flows' paths are in
// simulate-flow.spec.ts. SHOTS_DIR saves a full-page screenshot of each state.
import { expect, test, type Page } from "@playwright/test";
import { approveWorld, mockApprove, simWorld, type SimWorld } from "./fixtures/approve";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const URL = "/requests/?cr=CR-1061&tab=simulate";
const LENA = "lena.brandt";

interface Shot {
  name: string;
  url: string;
  world: Partial<SimWorld>;
  ready: string;
  act?: (page: Page) => Promise<void>;
}

async function tryOne(page: Page) {
  await page.getByRole("button", { name: "Add your own record" }).click();
  await page.getByLabel("Customer", { exact: true }).fill("C-0999");
  await page.getByLabel("Earlier paid", { exact: true }).fill("2");
  await page.getByLabel("Total (USD)", { exact: true }).fill("14250");
  await page.getByLabel("Currency", { exact: true }).selectOption("USD");
  await page.getByRole("button", { name: "Run in the sandbox" }).click();
  await expect(page.getByRole("table", { name: "Your records and their results" })).toBeVisible();
}

/** Try a record while the sandbox is too slow: the calm error with Try again. */
async function trySlow(page: Page) {
  await page.getByRole("button", { name: "Add your own record" }).click();
  await page.getByLabel("Customer", { exact: true }).fill("C-0999");
  await page.getByLabel("Earlier paid", { exact: true }).fill("2");
  await page.getByLabel("Total (USD)", { exact: true }).fill("14250");
  await page.getByLabel("Currency", { exact: true }).selectOption("USD");
  await page.getByRole("button", { name: "Run in the sandbox" }).click();
  await expect(page.getByText("Running this record took longer than 20 seconds.")).toBeVisible();
}

const SHOTS: Shot[] = [
  { name: "s1-agree", url: URL, world: {}, ready: "results agree on 4 of 6 scenarios" },
  {
    name: "s1-agree-open",
    url: `${URL}&code=erp&scenario=S7`,
    world: {},
    ready: "Differences from run 1 are underlined.",
  },
  {
    name: "s1-rule",
    url: URL,
    world: { branches: true },
    ready: "When the order is in euros",
  },
  {
    name: "s1-rule-popover",
    url: URL,
    world: {},
    ready: "How the change flows",
    act: async (page) => {
      await page.locator("#rule-erp-a1").getByRole("button", { name: /^D1: / }).click();
      await expect(page.getByRole("dialog", { name: "D1" })).toBeVisible();
    },
  },
  { name: "s1-code", url: `${URL}&flow=code`, world: {}, ready: "Where the draft lands" },
  {
    name: "s1-trace",
    url: `${URL}&trace=s5`,
    world: {},
    ready: "Every value is from running the code in the sandbox",
  },
  { name: "s1-held", url: URL, world: { state: "unheld" }, ready: "The simulation didn't hold" },
  {
    name: "s1-held-confirm",
    url: URL,
    world: { state: "unheld" },
    ready: "The simulation didn't hold",
    act: async (page) => {
      await page.locator("#simulate-held").getByRole("button", { name: "Run again" }).click();
      await expect(page.getByRole("group", { name: /Run PROTOLAB again\?/ })).toBeVisible();
    },
  },
  {
    name: "s1-held-agree",
    url: URL,
    world: { state: "unheld-agree" },
    ready: "agree on none of the 6 scenarios",
  },
  {
    name: "s1-held-other",
    url: URL,
    world: { state: "unheld", user: LENA },
    ready: "who raised this request, or an admin can run it again",
  },
  { name: "s1-change-patch", url: `${URL}&code=erp`, world: {}, ready: "Code patch" },
  { name: "s1-change-formula", url: `${URL}&code=ana`, world: {}, ready: "Formula change" },
  {
    name: "s1-change-none",
    url: `${URL}&code=erp&run=3`,
    world: {},
    ready: "This run didn't write a change for ERPNext.",
  },
  {
    name: "s1-change-refused",
    url: `${URL}&code=erp&run=2`,
    world: { draftRefused: true },
    ready: "PROTOLAB set aside this run's change",
  },
  {
    name: "s1-change-unparsed",
    url: `${URL}&code=erp`,
    world: { badPatch: true },
    ready: "This change didn't parse, so it isn't shown.",
  },
  {
    name: "s1-change-predraft",
    url: `${URL}&code=ana`,
    world: { preDraft: true },
    ready: "This simulation ran before PROTOLAB drafted changes.",
  },
  {
    name: "s1-change-predraft-code",
    url: `${URL}&code=erp`,
    world: { preDraft: true, user: LENA },
    ready: "A new run shows the change as a diff.",
  },
  {
    // No draft (from before drafts): the change lists the sources, so it opens on Sandbox code.
    name: "s1-sandbox-predraft",
    url: `${URL}&code=ana&sandbox=ana`,
    world: { preDraft: true },
    ready: "The functions the sandbox ran to compute the figures",
  },
  {
    name: "s1-change-consumer",
    url: `${URL}&code=ana`,
    world: { consumer: true },
    ready: "No change to IQ Revenue Plan: it stays as it is.",
  },
  {
    name: "s1-sandbox",
    url: `${URL}&code=erp&sandbox=erp&pane=code`,
    world: {},
    ready: "The functions the sandbox ran to compute the figures",
  },
  // &sandbox=<system> opens on Cited source, for anyone.
  {
    name: "s1-sandbox-source",
    url: `${URL}&code=erp&sandbox=erp`,
    world: { user: LENA },
    ready: "Hide sandbox code",
  },
  { name: "s1-change-editor", url: `${URL}&code=erp`, world: { user: LENA }, ready: "Code patch" },
  { name: "s1-drafting", url: URL, world: { state: "running" }, ready: "PROTOLAB is simulating" },
  { name: "s1-disagree", url: URL, world: { state: "disagree" }, ready: "LOGIQ asked a question." },
  {
    name: "s1-refused",
    url: URL,
    world: { state: "refused" },
    ready: "run 3 didn't run everywhere",
  },
  {
    name: "s1-nologic",
    url: URL,
    world: { state: "no_logic" },
    ready: "No logic found for this requirement",
  },
  { name: "s1-kept", url: URL, world: { kept: 1, user: LENA }, ready: "1 of 10 kept" },
  {
    name: "s1-cap",
    url: URL,
    world: { kept: 10, user: LENA },
    ready: "10 of 10 kept",
    act: tryOne,
  },
  {
    name: "s1-try",
    url: URL,
    world: { user: LENA },
    ready: "Try your own record",
    act: tryOne,
  },
  {
    name: "s1-try-slow",
    url: URL,
    world: { user: LENA, tryDown: 504 },
    ready: "Try your own record",
    act: trySlow,
  },
  {
    name: "s1-anaonly",
    url: URL,
    world: { consumer: true },
    ready: "Consumer · must match",
  },
  {
    name: "s1-bare",
    url: URL,
    world: { bare: true },
    ready: "How the change flows",
  },
  {
    name: "s1-none",
    url: URL,
    world: { state: "none" },
    ready: "PROTOLAB hasn't simulated this request yet",
  },
  { name: "s1-fail", url: URL, world: { state: "fail" }, ready: "The simulation didn't load" },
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
      await mockApprove(page, simWorld(shot.world), approveWorld());
      await page.goto(shot.url);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.act) await shot.act(page);
      await noAxeViolations(page);
      const overflows = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(overflows, `overflows horizontally at ${size.label}`).toBe(false);
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

async function open(page: Page, url: string, world: Partial<SimWorld> = {}) {
  const w = simWorld(world);
  await mockApprove(page, w, approveWorld());
  await page.goto(url);
  await expect(page.getByRole("heading", { name: /^PROTOLAB ran 3 times/ })).toBeVisible();
  return w;
}

test("the stage's Re-run confirms in place; Esc returns focus, Run again shows the drafting card", async ({
  page,
}) => {
  const world = await open(page, URL);
  const stage = page.getByRole("group", { name: "Where CR-1061 is" });
  // Re-run is the stage's alone: the run summary's footer has none.
  await expect(page.getByRole("button", { name: "Re-run" })).toHaveCount(1);
  const rerun = stage.getByRole("button", { name: "Re-run" });
  await rerun.focus();
  await page.keyboard.press("Enter");
  await expect(stage.getByRole("button", { name: "Run again" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(rerun).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(stage.getByRole("button", { name: "Run again" })).toBeFocused();
  await page.keyboard.press("Enter");
  const drafting = page.locator("[data-variant]").getByText("PROTOLAB is simulating");
  await expect(drafting).toBeFocused();
  await expect(page.locator("[data-variant]").getByRole("timer")).toBeVisible();
  expect(world.reruns).toBe(1);
  // The run finishes: focus moves to the run summary's heading, and it's announced.
  world.state = "ok";
  await expect(page.getByRole("heading", { name: /^PROTOLAB ran 3 times/ })).toBeFocused({
    timeout: 5000,
  });
  await expect(page.getByRole("status").filter({ hasText: "PROTOLAB finished:" })).toHaveCount(1);
  await noAxeViolations(page);
});

test("the didn't-hold card's Run again confirms in place; Esc returns focus, then the drafting card takes it", async ({
  page,
}) => {
  const world = simWorld({ state: "unheld" });
  await mockApprove(page, world, approveWorld());
  await page.goto(URL);
  const card = page.locator("#simulate-held");
  await expect(card.getByRole("heading", { name: "The simulation didn't hold" })).toBeVisible();
  await expect(page.getByRole("heading", { name: /^PROTOLAB ran/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Approve the behaviour" })).toHaveCount(0);
  // One primary in the view: the card's; the stage's Run again is secondary on Simulate.
  const primaries = await page
    .locator("a, button")
    .evaluateAll((els) => els.filter((el) => el.classList.contains("bg-accent")).length);
  expect(primaries).toBe(1);
  const again = card.getByRole("button", { name: "Run again" });
  await again.focus();
  await page.keyboard.press("Enter");
  await expect(card.getByRole("button", { name: "Run again" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(again).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter");
  await expect(page.locator("[data-variant]").getByText("PROTOLAB is simulating")).toBeFocused();
  expect(world.reruns).toBe(1);
  // It doesn't hold again: focus moves to the card, and it's announced.
  world.state = "unheld";
  await expect(page.locator("#simulate-held")).toBeFocused({ timeout: 5000 });
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "PROTOLAB finished, but the simulation didn't hold." }),
  ).toHaveCount(1);
});

test("the stage's Run again on a simulation that didn't hold moves focus to the drafting card, then back to the card", async ({
  page,
}) => {
  const world = simWorld({ state: "unheld" });
  await mockApprove(page, world, approveWorld());
  await page.goto(URL);
  const stage = page.getByRole("group", { name: "Where CR-1061 is" });
  await stage.getByRole("button", { name: "Run again" }).click();
  await stage.getByRole("button", { name: "Run again" }).click();
  await expect(page.locator("[data-variant]").getByText("PROTOLAB is simulating")).toBeFocused();
  expect(world.reruns).toBe(1);
  world.state = "unheld";
  await expect(page.locator("#simulate-held")).toBeFocused({ timeout: 5000 });
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "PROTOLAB finished, but the simulation didn't hold." }),
  ).toHaveCount(1);
  await noAxeViolations(page);
});

test("Keep a tried record: it's sent, PROTOLAB runs again, and the drafting card takes focus", async ({
  page,
}) => {
  const world = await open(page, URL, { user: LENA });
  await tryOne(page);
  await expect(page.getByRole("status").filter({ hasText: "Ran Y1 in the sandbox" })).toHaveCount(
    1,
  );
  await page.getByRole("button", { name: "Keep this scenario, Y1" }).click();
  await expect(page.getByRole("tabpanel").getByText("PROTOLAB is simulating")).toBeFocused();
  expect(world.keptBodies).toEqual([
    {
      record: { customer: "C-0999", earlier_paid: 2, total_cents: 1425000, currency: "USD" },
      kind: "normal",
      title: "Your record",
      simulation_id: "SIM-0007",
    },
  ]);
  // The re-run finishes: K-a1b2c3d0 is in the scenarios and the count reads 1 of 10.
  world.state = "ok";
  await expect(page.getByText("1 of 10 kept")).toBeVisible({ timeout: 5000 });
  await expect(
    page.getByText("K-a1b2c3d0 · Northgate Clinics, kept from Try your own"),
  ).toBeVisible();
});

test("after Keep, the gap before the worker starts reads as queued, then the run picks up", async ({
  page,
}) => {
  const world = await open(page, URL, { user: LENA, lag: 1 });
  await tryOne(page);
  await page.getByRole("button", { name: "Keep this scenario, Y1" }).click();
  await expect(
    page.getByText("Queued: PROTOLAB starts when the worker picks it up."),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: /^PROTOLAB ran 3 times/ })).toBeVisible();
  await expect(page.getByText(/^Queued:/)).toBeHidden({ timeout: 6000 });
  await expect(page.getByRole("tabpanel").getByText("PROTOLAB is simulating")).toBeVisible();
  expect(world.keptBodies).toHaveLength(1);
  await noAxeViolations(page);
});

test("Keep in sign-off confirms in place; Esc returns focus to the row's Keep", async ({
  page,
}) => {
  const world = await open(page, URL, { user: LENA, signoff: true });
  await tryOne(page);
  const keep = page.getByRole("button", { name: "Keep this scenario, Y1" });
  await keep.click();
  await expect(page.getByText("This adds Y1 to the contract.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Keep Y1" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(keep).toBeFocused();
  expect(world.keptBodies).toHaveLength(0);
});

test("Show runs and View code open inline, kept in the URL", async ({ page }) => {
  await open(page, URL);
  await page.getByRole("button", { name: "Show runs for S7" }).click();
  await expect(page).toHaveURL(/scenario=S7/);
  await expect(page.getByRole("table", { name: /S7: Net total after the change/ })).toContainText(
    "$18,220.00",
  );
  await page.getByRole("button", { name: /View code/ }).click();
  await expect(page).toHaveURL(/code=erp/);
  await expect(page.getByRole("region", { name: /^Code patch for ERPNext/ })).toBeVisible();
  await noAxeViolations(page);
});

test("an editor opens the sandbox code: Cited source first, the arrow keys move to Sandbox code, kept in the URL", async ({
  page,
}) => {
  await open(page, `${URL}&code=erp`, { user: LENA });
  await expect(page.getByRole("region", { name: /^Code patch for ERPNext/ })).toBeVisible();
  const toggle = page.getByRole("button", { name: "View sandbox code" });
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/sandbox=erp/);
  const hide = page.getByRole("button", { name: "Hide sandbox code" });
  await expect(hide).toHaveAttribute("aria-expanded", "true");
  await expect(hide).toBeFocused();
  const tabs = page.getByRole("tablist", { name: "ERPNext: cited source or sandbox code" });
  await expect(tabs.getByRole("tab")).toHaveText(["Cited source", "Sandbox code"]);
  const cited = page.getByRole("tab", { name: "Cited source" });
  await expect(cited).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("region", { name: "Cited source for ERPNext" })).toBeVisible();
  await expect(page.getByRole("region", { name: /Generated function/ })).toHaveCount(0);
  await page.keyboard.press("Tab");
  await expect(cited).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Sandbox code" })).toBeFocused();
  await expect(page).toHaveURL(/pane=code/);
  await expect(page.getByRole("region", { name: /Generated function for ERPNext/ })).toBeVisible();
  await expect(page.getByRole("region", { name: "Cited source for ERPNext" })).toHaveCount(0);
  await noAxeViolations(page);
  await page.keyboard.press("ArrowLeft");
  await expect(page).not.toHaveURL(/pane=code/);
  await expect(page.getByRole("region", { name: "Cited source for ERPNext" })).toBeVisible();
  await hide.focus();
  await page.keyboard.press("Enter");
  await expect(page).not.toHaveURL(/sandbox=erp/);
  await expect(page.getByRole("button", { name: "View sandbox code" })).toBeFocused();
  await expect(page.getByRole("tab", { name: "Cited source" })).toHaveCount(0);
});

test("an editor's &sandbox=erp&pane=code link opens on Sandbox code", async ({ page }) => {
  await open(page, `${URL}&code=erp&sandbox=erp&pane=code`, { user: LENA });
  await expect(page.getByRole("tab", { name: "Sandbox code" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.getByRole("region", { name: /Generated function for ERPNext/ })).toBeVisible();
});

for (const size of WIDTHS) {
  test(`a long formula wraps inside its card at ${size.label}, never scrolling sideways`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await open(page, `${URL}&code=ana`, { preDraft: true });
    const sources = page.getByRole("region", { name: "Cited source for IQ Revenue Plan" });
    await expect(sources).toHaveCount(3);
    for (const region of await sources.all()) {
      const sideways = await region.evaluate((el) => el.scrollWidth > el.clientWidth);
      expect(sideways).toBe(false);
    }
    await expect(page.getByText("(empty formula)")).toBeVisible();
    const label = page.getByText("…/REV01/Net Price as of 3 days ago");
    await expect(label).toHaveAttribute("title", /^\d{1,2} \w{3} \d{4}, \d\d:\d\d$/);
  });
}
