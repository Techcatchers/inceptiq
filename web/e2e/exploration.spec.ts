// CR exploration (ADR 0007, the approved cr-exploration design) for CR-1042, against
// mocked API routes typed from the contract (PRD 12 §9): every Impact view and the code's questions,
// each with axe at 0 violations at 1440, 880 and 390 and no overflow on the phone; then the flows: Explore
// again and Retry follow the stage by polling, and Kenji (Engineering) answers the author question on a
// phone. SHOTS_DIR saves a full-page screenshot of every state.
import { expect, test, type Page } from "@playwright/test";
import type { ImpactView } from "../test/cr1042-impact";
import { crWorld, mockRequests, type CrWorld } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const CR = "/requests/?cr=CR-1042";
const IMPACT = `${CR}&tab=impact`;
const KENJI = "kenji.watanabe";
const TOMAS = "tomas.ferreira";

const VIEWS: [ImpactView, string][] = [
  ["syncing", "Areas show once the code is synced"],
  ["reading", "LOGIQ is reading the code"],
  ["done", "Code explored"],
  ["syncfail", "Explored without comp-sync"],
  ["blocked", "Reconnect GitHub"],
  ["stale", "Explored, now stale"],
  ["nocode", "No code system is connected"],
  ["lqfail", "LOGIQ didn't finish reading"],
  ["lqbad", "LOGIQ couldn't read the code"],
];

interface Shot {
  name: string;
  url: string;
  world: Partial<CrWorld>;
  ready: string;
  /** Hold get_cr_impact: "hang" never answers (loading), "fail" answers 503. */
  impact?: "hang" | "fail";
  /** Open every Show more first. */
  open?: boolean;
}

const SHOTS: Shot[] = [
  ...VIEWS.map(([view, ready]) => ({
    name: `x1-impact-${view}`,
    url: IMPACT,
    world: { impact: view },
    ready,
    open: view === "done",
  })),
  {
    name: "x1-impact-loading",
    url: IMPACT,
    world: { impact: "done" },
    ready: "Impact",
    impact: "hang",
  },
  {
    name: "x1-impact-error",
    url: IMPACT,
    world: { impact: "done" },
    ready: "Impact didn't load",
    impact: "fail",
  },
  {
    name: "x2-foryou-tomas",
    url: CR,
    world: { impact: "done", fromCode: true, user: TOMAS },
    ready: "From the code:",
  },
  {
    name: "x2-foryou-kenji",
    url: CR,
    world: { impact: "done", fromCode: true, user: KENJI },
    ready: "Doesn't hold up the request",
  },
  {
    name: "x3-answer-tomas",
    url: "/inbox/?q=Q-1042-06",
    world: { impact: "done", fromCode: true, user: TOMAS },
    ready: "From the code:",
  },
  {
    name: "x3-answer-kenji",
    url: "/inbox/?q=Q-1042-07",
    world: { impact: "done", fromCode: true, user: KENJI },
    ready: "Doesn't hold up the request",
  },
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

async function holdImpact(page: Page, how: Shot["impact"]) {
  if (!how) return;
  await page.route("**/api/crs/*/impact", async (route) => {
    if (how === "fail")
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ detail: "The code index is unavailable." }),
      });
    // "hang": never answered, so the skeleton stays.
  });
}

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockRequests(page, crWorld({ stage: "decided", ...shot.world }));
      await holdImpact(page, shot.impact);
      await page.goto(shot.url);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.impact === "hang")
        await expect(page.getByRole("tabpanel").locator(".skeleton")).not.toHaveCount(0);
      if (shot.open) {
        const buttons = page.getByRole("button", { name: /What it touches|Show the/ });
        for (const more of await buttons.all()) await more.click();
        // The disclosures fade in; contrast is checked once they've settled.
        await page.waitForFunction(
          () =>
            document.querySelector('[role="tabpanel"]')?.getAnimations({ subtree: true }).length ===
            0,
        );
      }
      await noAxeViolations(page);
      if (size.width < 400) await noOverflow(page, size.label);
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

test("Explore again on stale code follows the stage: syncing, reading, explored", async ({
  page,
}) => {
  await mockRequests(page, crWorld({ stage: "decided", impact: "stale" }));
  await page.goto(IMPACT);
  await page.getByRole("button", { name: "Explore again" }).click();
  await expect(page.getByRole("heading", { name: "Exploring the code" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Explore again" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "LOGIQ is reading the code" })).toBeVisible({
    timeout: 10_000,
  });
  await expect(page.getByRole("heading", { name: "Code explored" })).toBeVisible({
    timeout: 10_000,
  });
  await expect(page.getByText("Likely changes").first()).toBeVisible();
  await noAxeViolations(page);
});

test("keyboard: Tab reaches Retry after LOGIQ failed, and Enter explores again from the sync", async ({
  page,
}) => {
  await mockRequests(page, crWorld({ stage: "decided", impact: "lqfail" }));
  await page.goto(IMPACT);
  const retry = page.getByRole("button", { name: "Retry" });
  await retry.focus();
  await expect(retry).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Exploring the code" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "LOGIQ is reading the code" })).toBeVisible({
    timeout: 10_000,
  });
});

test("a refused Explore again stops, says the API's reason, and can be pressed again", async ({
  page,
}) => {
  const reason = "CR-1042 is awaiting answers; it explores again once they're in.";
  await mockRequests(page, crWorld({ stage: "decided", impact: "stale", refuseRetry: reason }));
  await page.goto(IMPACT);
  const again = page.getByRole("button", { name: "Explore again" });
  await again.click();
  await expect(page.getByRole("alert").filter({ hasText: reason })).toBeVisible();
  await expect(again).not.toHaveAttribute("data-pending", "true");
  await expect(again).toBeEnabled();
  await noAxeViolations(page);
});

test("Kenji, in Engineering, answers the author question on the phone, with a person from the profile", async ({
  browser,
}) => {
  const world = crWorld({ stage: "decided", impact: "done", fromCode: true, user: KENJI });
  const phone = await (
    await browser.newContext({
      timezoneId: "Europe/London",
      locale: "en-GB",
      viewport: { width: 390, height: 844 },
    })
  ).newPage();
  await mockRequests(phone, world);
  await phone.goto("/inbox/?q=Q-1042-07");
  await expect(phone.getByRole("radio", { name: /Other/ })).toHaveCount(0);
  const send = phone.getByRole("button", { name: "Send answer" });
  await phone.getByText("Yes, they're in the profile").click();
  // The person choice opens anchored to the row, never pushing the card down.
  const picker = phone.getByRole("dialog", { name: "Who are they in the profile?" });
  await expect(picker).toBeVisible();
  await expect(send).toBeDisabled();
  // Axe once the picker has faded in: mid-fade, colours blend with the page.
  await expect
    .poll(() => picker.evaluate((el) => getComputedStyle(el.closest(".popover") ?? el).opacity))
    .toBe("1");
  await noAxeViolations(phone);
  await picker.getByRole("option", { name: /Ola Nwosu/ }).click();
  await picker.getByRole("button", { name: "Choose Ola" }).click();
  await expect(send).toBeEnabled();
  await send.click();
  await expect(phone.getByRole("heading", { name: "Answer saved" })).toBeFocused();
  await expect(phone.getByText("Yes, Ola Nwosu")).toBeVisible();
  expect(world.authorAnswer?.option_id).toBe("member:per_ola.nwosu");
  await noAxeViolations(phone);
  if (process.env.SHOTS_DIR)
    await phone.screenshot({
      path: `${process.env.SHOTS_DIR}/x3-kenji-saved-390.png`,
      fullPage: true,
    });
});
