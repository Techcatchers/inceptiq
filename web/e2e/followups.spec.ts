// CR follow-ups (ADR 0008) for CR-1042, against mocked API routes typed from the contract (PRD 12
// §9): Finance's commission-expense card in each state, S9's flagged variance, Impact's sync times,
// decision tags, stale reason and Data models card, and the owner's reply reopening the request. Each
// state with axe at 0 violations at 1440, 880 and 390 and no overflow on the phone. SHOTS_DIR saves a
// full-page screenshot of each.
import { expect, test, type Page } from "@playwright/test";
import { crWorld, mockRequests, type CrWorld } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const CR = "/requests/?cr=CR-1042";
const SIMULATE = `${CR}&tab=simulate`;
const IMPACT = `${CR}&tab=impact`;
const TOMAS = "tomas.ferreira";

interface Shot {
  name: string;
  url: string;
  world: Partial<CrWorld>;
  ready: string;
  /** Open these Show more buttons first. */
  open?: RegExp;
  act?: (page: Page) => Promise<void>;
}

const SHOTS: Shot[] = [
  {
    name: "f1-expense",
    url: SIMULATE,
    world: { stage: "decided", user: TOMAS },
    ready: "Forecast is overstated by $8,000",
    open: /How it's computed/,
  },
  {
    name: "f1-expense-refused",
    url: SIMULATE,
    world: { stage: "decided", user: TOMAS, expense: "refused" },
    ready: "there's no total",
  },
  {
    name: "f1-expense-absent",
    url: SIMULATE,
    world: { stage: "decided", user: TOMAS, expense: "absent" },
    ready: "⟨$⟩",
  },
  {
    name: "f1-expense-error",
    url: SIMULATE,
    world: { stage: "decided", user: TOMAS, expense: "fail" },
    ready: "Commission expense didn't load",
  },
  {
    name: "f2-s9",
    url: `${SIMULATE}&cases=exception`,
    world: { stage: "decided" },
    ready: "$4,000 variance flagged",
  },
  {
    name: "f3-impact-done",
    url: IMPACT,
    world: { stage: "decided", impact: "done" },
    ready: "5 files in erpnext",
    open: /Show 2 more|What it touches|Show the/,
  },
  {
    name: "f3-impact-stale",
    url: IMPACT,
    world: { stage: "decided", impact: "stale" },
    ready: "Stale: explored at a91f0c2; now at c03d7e1",
  },
  {
    name: "f3-impact-no-models",
    url: IMPACT,
    world: { stage: "decided", impact: "done", dataModels: [] },
    ready: "None found",
  },
  {
    name: "f3-foryou-kenji",
    url: CR,
    world: { stage: "decided", impact: "done", fromCode: true, user: "kenji.watanabe" },
    ready: "From the code:",
  },
  {
    name: "f4-reread",
    url: `${CR}&tab=conversation`,
    world: { stage: "awaiting" },
    ready: "LOGIQ is reading the request again",
    act: async (page) => {
      const reply = page.getByRole("textbox", { name: "Reply" });
      await reply.fill("Credits count only when Finance tagged them to the deal.");
      await reply.press("Enter");
    },
  },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

async function settle(page: Page) {
  await page.waitForFunction(
    () =>
      document.querySelector('[role="tabpanel"]')?.getAnimations({ subtree: true }).length === 0,
  );
}

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockRequests(page, crWorld(shot.world));
      await page.goto(shot.url);
      if (shot.act) await shot.act(page);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.open) {
        for (const more of await page.getByRole("button", { name: shot.open }).all())
          await more.click();
        await settle(page);
      }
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

test("the owner's reply on a phone: Reopened, LOGIQ reads again, then it's done", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockRequests(page, crWorld({ stage: "awaiting" }));
  await page.goto(`${CR}&tab=conversation`);
  const reply = page.getByRole("textbox", { name: "Reply" });
  await reply.fill("Credits count only when Finance tagged them to the deal.");
  await page.getByRole("button", { name: "Send reply" }).click();
  await expect(page.getByText("The owner replied")).toBeVisible();
  await expect(page.getByRole("tabpanel").getByText(/LOGIQ is reading your reply/)).toBeVisible();
  // The stage says it too, at the top.
  await expect(
    page
      .getByRole("group", { name: "Where CR-1042 is" })
      .getByText("LOGIQ is reading your reply", { exact: true })
      .first(),
  ).toBeVisible();
  await expect(page.getByText(/Nothing new to ask; still waiting on D4/)).toBeVisible({
    timeout: 10_000,
  });
  await expect(
    page.getByRole("heading", { name: "LOGIQ is reading the request again" }),
  ).toHaveCount(0);
  await noAxeViolations(page);
});

test("a figure on Finance's card opens and focuses its working", async ({ page }) => {
  await mockRequests(page, crWorld({ stage: "decided", user: TOMAS }));
  await page.goto(SIMULATE);
  await page
    .getByRole("link", { name: /^\$20,000 ?: how DL-4502 is computed under the behaviour$/ })
    .click();
  await expect(page.locator("#expense-DL-4502-behaviour")).toBeFocused();
  await expect(page.locator("#expense-DL-4502-behaviour")).toContainText("Behaviour:");
});
