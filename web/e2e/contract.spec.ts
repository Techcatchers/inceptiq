// The Contract page (the generic-simulate design; ADR 0012 §9) for CR-1061, against mocked
// API routes typed from the schema (PRD 12 §9): every state with axe at 0 violations at 1440, 880 and
// 390 and no overflow on the phone, then the keyboard paths: Sign with Undo, picking a department, the
// flow's two views and browser Back, See them and In the flow moving focus, a matrix cell, and v2's
// History. SHOTS_DIR saves a
// full-page screenshot of each state.
import { expect, test, type Page } from "@playwright/test";
import { contractWorld, mockContract, type ContractWorld } from "./fixtures/contract";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const URL = "/requests/contract/?cr=CR-1061";
const KENJI = "kenji.watanabe";

interface Shot {
  name: string;
  url: string;
  world: Partial<ContractWorld>;
  ready: string;
  /** Done first, on the page's installed clock. */
  act?: (page: Page) => Promise<void>;
}

/** Sign, then let the 10-second window pass (the page's clock is installed). */
async function signNow(page: Page) {
  await page.getByRole("button", { name: "Sign v1" }).click();
  await page.clock.runFor(10_000);
}

/** Run checks (a 202), then one 3-second poll that finds the re-derivation done. */
async function runChecks(page: Page) {
  await page.getByRole("button", { name: "Run checks" }).click();
  await expect(page.getByText("Reading ERPNext at b72e0d1…")).toBeVisible();
  await page.clock.runFor(3_000);
}

const SHOTS: Shot[] = [
  { name: "c1-signing", url: URL, world: {}, ready: "Sign v1 for Finance" },
  {
    name: "c1-sign-both",
    url: URL,
    world: { tagged: "tomas.ferreira" },
    ready: "You also sign personally",
  },
  {
    name: "c1-sign-person",
    url: URL,
    world: { tagged: "lena.brandt", user: "lena.brandt" },
    ready: "Sign v1 as yourself",
  },
  { name: "c1-sign-several", url: URL, world: { multi: true }, ready: "Sign for" },
  {
    name: "c1-refused",
    url: URL,
    world: { signRefused: 403 },
    ready: "Someone else signed for Finance first",
    act: signNow,
  },
  { name: "c2-waiting", url: URL, world: { user: KENJI }, ready: "Waiting on Finance" },
  {
    name: "c2-waiting-person",
    url: URL,
    world: { user: KENJI, tagged: "lena.brandt", lapsed: true },
    ready: "left the project",
  },
  {
    name: "c2-waiting-nobody",
    url: URL,
    world: { user: KENJI, nobody: true },
    ready: "nobody in this project signs off for it yet",
  },
  {
    name: "c3-signed-assigned",
    url: URL,
    world: { state: "signed", user: KENJI, multi: true },
    ready: "signed by Tomás Ferreira (assigned)",
  },
  {
    name: "c2-approved-alone",
    url: URL,
    world: { user: KENJI, alone: true },
    ready: "Approved · conformance runs next",
  },
  {
    name: "c3-signed",
    url: URL,
    world: { state: "signed", user: KENJI },
    ready: "6 checks to fix",
  },
  {
    name: "c3-flow-rule",
    url: URL,
    world: { state: "signed", user: KENJI, withFlow: true },
    ready: "What the request does, step by step",
  },
  {
    name: "c3-flow-code",
    url: `${URL}&flow=code&trace=s5`,
    world: { state: "signed", user: KENJI, withFlow: true },
    ready: "Where the draft lands",
  },
  {
    name: "c4-decisions",
    url: `${URL}&tab=decisions`,
    world: {},
    ready: "A returned order doesn't count",
  },
  {
    name: "c5-scenarios",
    url: `${URL}&tab=scenarios`,
    world: {},
    ready: "Left out of the contract",
  },
  {
    name: "c6-conformance",
    url: `${URL}&tab=conformance&cell=S1.ana`,
    world: { state: "signed", user: KENJI },
    ready: "Not checked · waits for proposed Loyalty Eligible?",
  },
  {
    name: "c6-conformance-fixed",
    url: `${URL}&tab=conformance&cell=S1.erp`,
    world: { state: "fixed", user: KENJI },
    ready: "re-derived at",
  },
  { name: "c6-not-run", url: `${URL}&tab=conformance`, world: {}, ready: "Not run yet" },
  {
    name: "c6-rederiving",
    url: `${URL}&tab=conformance`,
    world: { state: "signed", user: KENJI, pending: Infinity },
    ready: "Reading ERPNext at b72e0d1…",
  },
  {
    name: "c6-stalled",
    url: `${URL}&tab=conformance`,
    world: { state: "signed", user: KENJI, reads: Infinity },
    ready: "Still reading after 5 minutes.",
    act: async (page) => {
      await runChecks(page);
      await page.clock.runFor(300_000);
    },
  },
  {
    name: "c6-rederived",
    url: `${URL}&tab=conformance&cell=S1.erp`,
    world: { state: "signed", user: KENJI, reads: 0 },
    ready: "Checked at 15:40 · ERPNext re-derived at b72e0d1",
    act: runChecks,
  },
  {
    name: "c6-refused",
    url: `${URL}&tab=conformance&cell=S1.erp`,
    world: { state: "signed", user: KENJI, reads: 0, lands: "refused" },
    ready: "didn't pass its checks",
    act: runChecks,
  },
  {
    name: "c6-refs-gone",
    url: `${URL}&tab=conformance&cell=S1.erp`,
    world: { state: "signed", user: KENJI, reads: 0, lands: "refs_gone" },
    ready: "isn't at b72e0d1 any more",
    act: runChecks,
  },
  {
    name: "c6-differs",
    url: `${URL}&tab=conformance&cell=S1.ana`,
    world: { state: "signed", user: KENJI, reads: 0, lands: "differs" },
    ready: "Fail · breaks D3",
    act: runChecks,
  },
  { name: "c7-drafts", url: `${URL}&tab=drafts`, world: {}, ready: "Schema change" },
  { name: "c8-v2", url: URL, world: { state: "v2" }, ready: "Sign v2 for Finance" },
  {
    name: "c8-v2-history",
    url: `${URL}&tab=history&v=1`,
    world: { state: "v2" },
    ready: "v1 was superseded",
  },
  { name: "c9-bare", url: `${URL}&tab=drafts`, world: { bare: true }, ready: "Unit tests" },
  { name: "c10-none", url: URL, world: { state: "none" }, ready: "No contract yet" },
  {
    name: "c10-superseded",
    url: URL,
    world: { state: "none", built: true },
    ready: "v1 was superseded",
  },
  { name: "c11-error", url: URL, world: { state: "fail" }, ready: "contract didn't load" },
  {
    name: "c12-sim-gone",
    url: URL,
    world: { simGone: true },
    ready: "That simulation can't be found",
  },
  { name: "c13-sim-down", url: URL, world: { simDown: true }, ready: "runs didn't load" },
  {
    name: "c14-assumed",
    url: URL,
    world: { assumed: true },
    ready: "One value is assumed, not decided",
  },
  {
    name: "c15-moved",
    url: URL,
    world: { signRefused: 409 },
    ready: "v1 changed while you signed",
    act: signNow,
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
      await mockContract(page, contractWorld(shot.world));
      if (shot.act) await page.clock.install();
      await page.goto(shot.url);
      if (shot.act) await shot.act(page);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      await noAxeViolations(page);
      if (size.width < 400) {
        const overflows = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(overflows, `overflows horizontally at ${size.label}`).toBe(false);
      }
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

async function open(page: Page, url: string, world: Partial<ContractWorld> = {}) {
  const w = contractWorld(world);
  await mockContract(page, w);
  await page.goto(url);
  return w;
}

test("Sign holds 10 s with focus on its status, Undo returns focus to Sign, then it's sent", async ({
  page,
}) => {
  await page.clock.install();
  const world = await open(page, URL);
  const sign = page.getByRole("button", { name: "Sign v1" });
  await sign.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Signing v1 in 10 s")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Undo" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(sign).toBeFocused();
  await page.keyboard.press("Enter");
  await page.clock.runFor(10_000);
  await expect(page.getByText("Signed v1 for Finance")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Signed · conformance runs next" })).toBeFocused();
  expect(world.signed?.departments).toEqual(["dep_finance"]);
  await noAxeViolations(page);
});

for (const size of [
  { label: "1440", width: 1440, height: 900 },
  { label: "390", width: 390, height: 844 },
]) {
  test(`at ${size.label}, the keyboard picks a department and signs for it`, async ({ page }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await page.clock.install();
    const world = await open(page, URL, { multi: true });
    const comp = page.getByRole("checkbox", { name: "Compensation" });
    await comp.focus();
    await page.keyboard.press("Space");
    await expect(comp).not.toBeChecked();
    await expect(page.getByRole("heading", { name: "Sign v1 for Finance" })).toBeVisible();
    const sign = page.getByRole("button", { name: "Sign v1" });
    await sign.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByText("Signing v1 in 10 s")).toBeFocused();
    await page.clock.runFor(10_000);
    await expect(page.getByText("Signed v1 for Finance")).toBeVisible();
    expect(world.signed?.departments).toEqual(["dep_finance"]);
    await noAxeViolations(page);
    const overflows = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(overflows).toBe(false);
  });
}

test("a 409 while signing focuses the notice and shows v2", async ({ page }) => {
  await page.clock.install();
  await open(page, URL, { signRefused: 409 });
  await signNow(page);
  const notice = page.getByText("v1 changed while you signed: here's v2");
  await expect(notice).toBeVisible();
  await expect(page.locator("div[tabindex='-1']", { has: notice })).toBeFocused();
  await expect(page.getByRole("button", { name: "Sign v2" })).toBeVisible();
});

test("the matrix is one tab stop; the arrow keys reach a cell's button, and Enter opens it", async ({
  page,
}) => {
  await open(page, `${URL}&tab=conformance`, { state: "signed", user: KENJI });
  const grid = page.getByRole("grid", { name: /Conformance: every scenario/ });
  await expect(grid).toBeVisible();
  await page
    .getByRole("button", {
      name: /S1 · Repeat customer, mid-size order, ERPNext: Fail · Net total, Discount/,
    })
    .click();
  await page.keyboard.press("ArrowDown");
  await expect(
    page.getByRole("button", { name: /S2 · First order, not a repeat customer, ERPNext: Pass/ }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/cell=S2\.erp/);
  await expect(page.getByText("S2 × ERPNext")).toBeVisible();
  // One tab stop: Shift+Tab leaves the grid, and Tab comes back to the cell it left.
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("button", { name: /S2 · First order, not a repeat customer, ERPNext: Pass/ }),
  ).toBeFocused();
});

test("the flow's view is in the URL: the arrow keys switch it, and browser Back returns to it", async ({
  page,
}) => {
  await open(page, URL, { withFlow: true });
  const rule = page.getByRole("tab", { name: "The rule" });
  await expect(rule).toHaveAttribute("aria-selected", "true");
  await rule.focus();
  await page.keyboard.press("ArrowRight");
  await expect(page).toHaveURL(/flow=code/);
  await expect(
    page.getByRole("table", { name: "ERPNext's code path, in call order" }),
  ).toBeVisible();
  await page.getByRole("tab", { name: /History/ }).click();
  await expect(page).toHaveURL(/tab=history/);
  await page.goBack();
  await expect(
    page.getByRole("table", { name: "ERPNext's code path, in call order" }),
  ).toBeVisible();
});

test("an old flow=today link opens The rule", async ({ page }) => {
  await open(page, `${URL}&flow=today&dry=S5&step=2`, { withFlow: true });
  await expect(page.getByRole("tab", { name: "The rule" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.getByRole("group", { name: /Change flow/ })).toHaveCount(0);
});

test("In the flow switches to the code path and outlines the system, without scrolling the page to it", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const w = window as unknown as { reveals: number };
    w.reveals = 0;
    // Counted, not run: this test expects none.
    Element.prototype.scrollIntoView = () => {
      w.reveals++;
    };
  });
  await open(page, URL, { withFlow: true });
  await page.getByRole("link", { name: "In the flow for ERPNext" }).click();
  await expect(page.locator("#flow")).toBeFocused();
  await expect(page).toHaveURL(/flow=code/);
  await expect(page.getByRole("region", { name: "ERPNext" })).toHaveClass(/outline-accent/);
  expect(await page.evaluate(() => (window as unknown as { reveals: number }).reveals)).toBe(0);
});

test("See them and In the flow move focus to their card on Overview", async ({ page }) => {
  await open(page, `${URL}&tab=drafts`, { withFlow: true });
  await page.getByRole("link", { name: "See them" }).click();
  await expect(page.locator("#systems-touched")).toBeFocused();
  await page.getByRole("link", { name: "In the flow for ERPNext" }).click();
  await expect(page.locator("#flow")).toBeFocused();
  await page.getByRole("link", { name: "Drafts for uat-db" }).click();
  await expect(page.locator("#draft-db")).toBeFocused();
});

test("a matrix cell opens its evidence, and the left-out row's Why opens Scenarios", async ({
  page,
}) => {
  await open(page, `${URL}&tab=conformance`, { state: "signed", user: KENJI });
  await page
    .getByRole("button", {
      name: /S5 · Discount lands exactly on the cap, ERPNext: Fail · Net total, Discount/,
    })
    .click();
  await expect(page).toHaveURL(/cell=S5\.erp/);
  await expect(page.getByText("Fail · Net total, Discount differ")).toBeVisible();
  await page.getByRole("link", { name: /Why S11 was left out/ }).click();
  await expect(page.locator("#left-out")).toBeFocused();
});

test("v2's History says what superseded v1 and that its signatures reset", async ({ page }) => {
  await open(page, `${URL}&tab=history`, { state: "v2" });
  await expect(page.getByText("S12 added by Sofia Lindqvist.")).toBeVisible();
  await expect(page.getByText("Superseded", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "What changed" }).first().click();
  await expect(page.getByText("Scenarios added: S12")).toBeVisible();
  await noAxeViolations(page);
});

test("Run checks keeps focus while ERPNext is re-read, and the live region says when it's done", async ({
  page,
}) => {
  await page.clock.install();
  await open(page, `${URL}&tab=conformance`, { state: "signed", user: KENJI, reads: 1 });
  const run = page.getByRole("button", { name: "Run checks" });
  await run.focus();
  await page.keyboard.press("Enter");
  const region = page.getByRole("status").filter({ hasText: "PROTOLAB re-derives" });
  await expect(region).toHaveText(/Reading ERPNext at b72e0d1…/);
  await page.clock.runFor(3_000);
  await expect(region).toHaveText(/Reading ERPNext/);
  await page.clock.runFor(3_000);
  await expect(page.getByText("Checked at 15:40 · ERPNext re-derived at b72e0d1")).toBeVisible();
  await expect(run).toBeFocused();
  await expect(page.getByText("change target · code @ b72e0d1")).toBeVisible();
  await noAxeViolations(page);
});
