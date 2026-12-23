// ADR 0012 §12.15, Simulate while the evaluator scores, on CR-1061's two-run row against mocked API
// routes (test/simulate-evaluating.ts): the stage bar's evaluating line with no button, the drafting
// card on top, Combined's results marked Provisional, both runs' figures where they differ, and no
// Evaluation, close calls, Try your own, Keep or Approve. At 1440, 880 and 390 with axe at 0 and no
// sideways scroll on the phone. Then the finish: the view swaps in place, Approve returns, and focus
// lands on the run summary. SHOTS_DIR saves the evaluating state and the finished one.
import { expect, test, type Page } from "@playwright/test";
import { stageAt } from "../test/stage";
import { NOW } from "../test/timeline-scenes";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";
import { openTwo } from "./fixtures/two-runs";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const URL = "/requests/?cr=CR-1061&tab=simulate";
const EVALUATING =
  "Two runs · agree on 15 of 18 results · the evaluator is choosing which run to use";
const FINAL = "Two runs · agree on 15 of 18 results · 1 close call, asked";
const STAGE = stageAt({
  step: "simulate",
  state: "running",
  label: "PROTOLAB is evaluating which run to pick",
  detail: "Both runs finished · they agree on 15 of 18 results",
  agent: "PROTOLAB",
  since: "2026-11-15T14:30:00Z",
});

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

/** The fixture's afternoon: the run started at 14:30 on 15 Nov, so its timers read minutes. */
const CLOCK = new Date("2026-11-15T14:36:20Z");

const shot = async (page: Page, name: string) => {
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/${name}.png`, fullPage: true });
};

async function noSideways(page: Page, width: number) {
  if (width >= 400) return;
  const wide = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(wide, "overflows horizontally").toBe(false);
}

for (const size of WIDTHS) {
  test(`evaluating at ${size.label}: provisional results, no Approve, 0 axe violations`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await page.clock.setFixedTime(CLOCK);
    await openTwo(page, URL, { evaluating: Infinity, crStage: STAGE });
    await expect(page.getByRole("heading", { name: EVALUATING })).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "PROTOLAB is evaluating which run to pick" }),
    ).toBeVisible();
    await expect(
      page.getByText("Both runs finished · they agree on 15 of 18 results"),
    ).toBeVisible();
    await expect(page.getByText("Scoring both runs")).toBeVisible();
    await expect(page.getByText("Provisional", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("The evaluator is choosing").first()).toBeVisible();
    // Never reachable while it evaluates, nor anything that leads to it.
    await expect(page.getByRole("button", { name: /Approve/ })).toHaveCount(0);
    await expect(
      page.getByRole("link", { name: /Approve|Review in Simulate|Go to approval/ }),
    ).toHaveCount(0);
    await expect(page.getByRole("tab", { name: /Evaluation/ })).toHaveCount(0);
    await expect(page.getByRole("region", { name: /^Close calls/ })).toHaveCount(0);
    await expect(page.getByRole("region", { name: /^Try your own/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^Keep/ })).toHaveCount(0);
    await noAxeViolations(page);
    await noSideways(page, size.width);
    await shot(page, `01-simulate-evaluating-${size.label}`);
  });

  test(`finished at ${size.label}: the final results, Approve back`, async ({ page }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await page.clock.setFixedTime(CLOCK);
    await openTwo(page, URL, { evaluated: true });
    await expect(page.getByRole("heading", { name: FINAL })).toBeVisible();
    await expect(page.getByText("Provisional", { exact: true })).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Approve the behaviour" })).toBeVisible();
    await noAxeViolations(page);
    await noSideways(page, size.width);
    await shot(page, `02-simulate-finished-${size.label}`);
  });
}

test("the finish swaps the view in place and focus lands on the run summary", async ({ page }) => {
  await openTwo(page, URL, { evaluating: 2 });
  await expect(page.getByRole("heading", { name: EVALUATING })).toBeVisible();
  const summary = page.getByRole("heading", { name: FINAL });
  await expect(summary).toBeVisible({ timeout: 10_000 });
  await expect(summary).toBeFocused();
  await expect(page.getByText("Provisional", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("tab", { name: /Evaluation/ })).toBeVisible();
});

test("the stage bar while it evaluates: its words, no button", async ({ page }) => {
  await page.clock.setFixedTime(CLOCK);
  await openTwo(page, URL, { evaluating: Infinity, crStage: STAGE });
  const bar = page.locator('[aria-labelledby="stage-h"]');
  await expect(bar.getByText("PROTOLAB is evaluating which run to pick").first()).toBeVisible();
  await expect(bar.getByRole("link")).toHaveCount(0);
  const dir = process.env.SHOTS_DIR;
  if (dir) await bar.screenshot({ path: `${dir}/03-stage-bar-evaluating-1440.png` });
});

for (const size of WIDTHS.filter((w) => w.width !== 880))
  test(`the Timeline while it evaluates at ${size.label}: the runs' calls open`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await mockRequests(page, crWorld({ timeline: "evaluating", user: "sofia.lindqvist" }));
    await page.clock.setFixedTime(new Date(NOW));
    await page.goto("/requests/?cr=CR-1042&tab=timeline");
    await expect(
      page.getByText(
        "Evaluating which run to pick · the evaluator's calls are recorded when it finishes",
      ),
    ).toBeVisible();
    const step = page.getByRole("button", { name: /^PROTOLAB is simulating/ });
    await step.focus();
    await page.keyboard.press("Enter");
    await expect(
      page.getByRole("list", { name: "Calls for PROTOLAB is simulating" }),
    ).toBeVisible();
    // The running step's spinner turns for good: wait only for the disclosure's fade.
    await page.waitForFunction(
      () =>
        document
          .querySelector('[role="tabpanel"]')
          ?.getAnimations({ subtree: true })
          .every((a) => a.effect?.getTiming().iterations === Infinity) ?? true,
    );
    await noAxeViolations(page);
    await noSideways(page, size.width);
    await shot(page, `04-timeline-evaluating-${size.label}`);
  });
