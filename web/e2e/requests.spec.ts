// The change-request screens (the app-screens design, screens 4–6, and the
// simulate-contract design, screen 1) for CR-1042, against mocked API routes typed from the
// contract (PRD 12 §9). Every state is checked with axe at 0 violations at 1440, 880 and 390, and for
// overflow on the phone; then the flows: send on Home → land on For you → answer on the phone →
// answered; Simulate's readings A–D and a threshold what-if asking the engine again. SHOTS_DIR saves a
// full-page screenshot of every state.
import { expect, test, type Page } from "@playwright/test";
import { crWorld, mockRequests, type CrWorld } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

const LONDON = { timezoneId: "Europe/London", locale: "en-GB" };
test.use(LONDON);

const CR = "/requests/?cr=CR-1042";
const SOFIA = "sofia.lindqvist";
const LENA = "lena.brandt";

interface Shot {
  name: string;
  url: string;
  world: Partial<CrWorld>;
  ready: string | RegExp;
}

const SHOTS: Shot[] = [
  {
    name: "4-home-first-run",
    url: "/",
    world: { stage: "none" },
    ready: "No suggestions yet. Refresh to prepare some from your connected systems.",
  },
  { name: "4-home-recent", url: "/", world: {}, ready: "Recent" },
  { name: "4-requests", url: "/requests/", world: {}, ready: /^\d+ requests?$/ },
  { name: "5-foryou-sofia", url: CR, world: {}, ready: "Waiting on 1 person" },
  {
    name: "5-foryou-lena",
    url: CR,
    world: { user: LENA },
    ready: "What happens to the rate once a rep's quarter passes quota?",
  },
  {
    name: "5-foryou-answered",
    url: CR,
    world: { user: LENA, stage: "decided" },
    ready: "Nothing waiting for you",
  },
  { name: "5-foryou-assign-role", url: CR, world: { unassigned: true }, ready: "Ask again" },
  {
    name: "s1-unpriced",
    url: `${CR}&tab=simulate`,
    world: { stage: "decided", unpriced: true },
    ready: /^Not priced yet/,
  },
  { name: "5-foryou-dispute", url: CR, world: { disputed: true }, ready: "Settle this" },
  {
    name: "5-foryou-run-failed",
    url: CR,
    world: { stage: "failed" },
    ready: "LOGIQ didn't finish",
  },
  { name: "5-conversation", url: `${CR}&tab=conversation`, world: {}, ready: "Oldest first" },
  { name: "5-impact", url: `${CR}&tab=impact`, world: {}, ready: "Not readable yet" },
  { name: "5-people", url: `${CR}&tab=people`, world: {}, ready: "Sign off · 3" },
  { name: "5-risk", url: `${CR}&tab=risk`, world: {}, ready: "How it's scored" },
  { name: "5-timeline", url: `${CR}&tab=timeline`, world: {}, ready: "Events" },
  { name: "5-contract", url: `${CR}&tab=contract`, world: {}, ready: "No contract yet" },
  { name: "s1-no-readings", url: `${CR}&tab=simulate`, world: {}, ready: "No readings yet" },
  {
    name: "s1-choosing",
    url: `${CR}&tab=simulate`,
    world: { stage: "decided" },
    ready: "Approve the behaviour",
  },
  {
    name: "s1-boundary",
    url: `${CR}&tab=simulate&cases=boundary`,
    world: { stage: "decided" },
    ready: "Accelerator starts above",
  },
  {
    name: "s1-engine-failed",
    url: `${CR}&tab=simulate`,
    world: { stage: "decided", failSimulation: true },
    ready: "The engine run didn't finish",
  },
  {
    name: "s1-tomas",
    url: `${CR}&tab=simulate`,
    world: { stage: "decided", user: "tomas.ferreira" },
    ready: "What it does to commission expense",
  },
  { name: "6-inbox", url: "/inbox/", world: { user: LENA }, ready: "Questions for you" },
  {
    name: "6-inbox-empty",
    url: "/inbox/",
    world: { user: LENA, stage: "decided" },
    ready: "Nothing waiting for you",
  },
  { name: "6-answer", url: "/inbox/?q=Q-1042-05", world: { user: LENA }, ready: "Send answer" },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

async function noOverflow(page: Page, label: string) {
  const overflows = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflows, `overflows horizontally at ${label}`).toBe(false);
}

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockRequests(page, crWorld(shot.world));
      await page.goto(shot.url);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      await noAxeViolations(page);
      if (size.width < 400) await noOverflow(page, size.label);
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

test("send on Home, land on For you, answer on the phone, see it answered", async ({ browser }) => {
  const world = crWorld({ stage: "none" });

  // Sofia, at her desk (the project has a connection): she types the request, Enter sends, and it
  // opens on For you.
  const desk = await (
    await browser.newContext({ ...LONDON, viewport: { width: 1440, height: 900 } })
  ).newPage();
  // The fixture asked its question on 13 Nov: pin the page's date two days on, so "asked … ago"
  // never ages into a plain date (formatRelative's 7 days; 20 Nov). Only Date: timers run.
  await desk.clock.setFixedTime(new Date("2026-11-15T12:00:00Z"));
  await mockRequests(desk, world);
  await desk.goto("/");
  const box = desk.getByRole("textbox", { name: "Describe a change in Commission FY27" });
  await box.fill("Pay 8% commission on closed deals, net of customer credits, from next quarter.");
  await box.press("Enter");
  await expect(desk).toHaveURL(/\/requests\/\?cr=CR-1042&tab=foryou/);
  await expect(desk.getByRole("tab", { name: "For you", selected: true })).toBeVisible();
  // LOGIQ runs for one poll, then the page shows what the request waits on.
  await expect(desk.getByText("Waiting on 1 person")).toBeVisible({ timeout: 10_000 });
  await expect(desk.getByText(/\(Compensation\).*asked .* ago/)).toBeVisible();
  await noAxeViolations(desk);

  // Lena, on her phone: the bell, her question, an answer.
  world.user = LENA;
  const phone = await (
    await browser.newContext({ ...LONDON, viewport: { width: 390, height: 844 } })
  ).newPage();
  await mockRequests(phone, world);
  await phone.goto("/");
  await phone.getByRole("button", { name: "Updates in Commission FY27, 1 waiting" }).click();
  await phone.getByRole("link", { name: /A question for Compensation/ }).click();
  await expect(phone).toHaveURL(/\/inbox\/\?q=Q-1042-05/);
  await phone.getByText("An accelerator: 1.5× the rate above 100% of quota").click();
  await expect(phone.getByRole("radio", { name: /An accelerator/ })).toBeChecked();
  await noAxeViolations(phone);
  await phone.getByRole("button", { name: "Send answer" }).click();
  await expect(phone.getByRole("heading", { name: "Answer saved" })).toBeFocused();
  await expect(phone.getByText("pinned to card v3")).toBeVisible();
  await expect(phone.getByText("An accelerator: 1.5× the rate above 100% of quota")).toBeVisible();
  await noAxeViolations(phone);

  // Back on the request, Lena's For you is the answered state.
  await phone.getByRole("link", { name: "Open CR-1042" }).click();
  await expect(phone.getByText("Nothing waiting for you")).toBeVisible();
  await expect(phone.getByText(/You answered D4 at 10:34/)).toBeVisible();
});

test("Simulate shows readings A–D from the engine, and a threshold what-if asks it again", async ({
  page,
}) => {
  const world = crWorld({ stage: "decided" });
  await mockRequests(page, world);
  await page.goto(`${CR}&tab=simulate&cases=boundary`);
  const readings = page.getByRole("table", { name: "What each reading pays" });
  for (const [reading, payout] of [
    ["A", "$24,000"],
    ["B", "$18,000"],
    ["C", "$20,000"],
    ["D", "$18,000"],
  ] as const) {
    await expect(
      readings.getByRole("row", {
        name: new RegExp(`^${reading} ·.*${payout.replaceAll("$", "\\$")}`),
      }),
    ).toBeVisible();
  }
  await expect(page.getByText("Under it, DL-4471 pays 8% × $225,000 = $18,000")).toBeVisible();

  // Enter on a payout opens the working and focuses it.
  await readings.getByRole("link", { name: /how reading C is computed/ }).press("Enter");
  await expect(page.locator("#working-C")).toBeFocused();
  await expect(page.locator("#working-C")).toContainText("8% × $250,000 = $20,000");

  // The boundary what-if: one step right on the threshold asks the engine with 105%.
  const before = world.simulations.length;
  const slider = page.getByRole("slider", { name: "Accelerator starts above" });
  await slider.focus();
  await slider.press("ArrowRight");
  await expect(page.getByText("You're trying values the decision didn't approve")).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "With your thresholds" })).toBeVisible();
  await expect
    .poll(() =>
      world.simulations
        .slice(before)
        .some((s) => s.runs.some((r) => r.rules.threshold_bp === 10_500)),
    )
    .toBe(true);
  await page.getByRole("button", { name: "Reset to the decision" }).click();
  // The cases table's column (the requester's expense card has one of the same name).
  await expect(
    page
      .getByRole("table", { name: /cases$/ })
      .getByRole("columnheader", { name: "Under the behaviour" }),
  ).toBeVisible();
});

test("approving a fingerprint that moved on says why, and shows the new version", async ({
  page,
}) => {
  const world = crWorld({ stage: "decided" });
  await mockRequests(page, world);
  await page.goto(`${CR}&tab=simulate`);
  const approve = page.getByRole("button", { name: "Approve the behaviour" });
  await expect(approve).toBeEnabled();
  world.moved = true; // a changed decision moved the fingerprint on since the page loaded
  await approve.click();
  await expect(
    page.getByText(/The behaviour has a newer version\. It wasn't approved/),
  ).toBeVisible();
  await expect(page.getByText(/fingerprint c0ffee1/)).toBeVisible(); // the new version is shown
  expect(world.stage).toBe("decided");
});

test("the engine run failing keeps the numbers stale and holds Approve", async ({ page }) => {
  await mockRequests(page, crWorld({ stage: "decided", failSimulation: true }));
  await page.goto(`${CR}&tab=simulate`);
  await expect(page.getByText("The engine run didn't finish")).toBeVisible();
  await expect(page.getByText("Approve waits for a fresh engine run")).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve the behaviour" })).toBeDisabled();
});

test("LOGIQ didn't finish: the stage's Try again confirms, queues it and the page follows", async ({
  page,
}) => {
  await mockRequests(page, crWorld({ stage: "failed" }));
  await page.goto(CR);
  await page.getByRole("button", { name: "Try again" }).click();
  await page.getByRole("button", { name: "Run again" }).click();
  await expect(page.getByText("Waiting on 1 person")).toBeVisible({ timeout: 10_000 });
});

test("a send that fails keeps the text and says nothing was sent", async ({ page }) => {
  await mockRequests(page, crWorld({ stage: "none", failCreate: true }));
  await page.goto("/");
  const box = page.getByRole("textbox", { name: "Describe a change in Commission FY27" });
  await box.fill("Pay 8% commission on closed deals.");
  await box.press("Enter");
  await expect(page.getByText("The request wasn't created")).toBeVisible();
  await expect(box).toHaveValue("Pay 8% commission on closed deals.");
  await noAxeViolations(page);
});

test("keyboard: arrow keys move between the CR's tabs, and the tab is in the URL", async ({
  page,
}) => {
  await mockRequests(page, crWorld({}));
  await page.goto(CR);
  await page.getByRole("tab", { name: /For you/ }).focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/tab=conversation/);
  await expect(page.getByText("Oldest first")).toBeVisible();
  await page.keyboard.press("End");
  await expect(page).toHaveURL(/tab=timeline/);
  await page.goBack();
  await expect(page).toHaveURL(/tab=conversation/);
});

test("a question that isn't waiting on you says so, with no form", async ({ page }) => {
  await mockRequests(page, crWorld({ user: SOFIA }));
  // Sofia opens Lena's question directly; it isn't in her inbox, so it says so instead of a form.
  await page.goto("/inbox/?q=Q-1042-05");
  await expect(page.getByText("This question isn't waiting on you")).toBeVisible();
});
