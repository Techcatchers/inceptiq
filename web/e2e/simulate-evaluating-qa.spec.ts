// QA for ADR 0012 §12.15 (Simulate while the evaluator scores), beyond simulate-evaluating.spec.ts:
// no Approve, Keep, Try your own or Evaluation reachable by keyboard or by URL (?view=evaluation,
// &run=2, #approve); every system card's pick-dependent blocks carry Provisional; a cell the runs
// differ on shows both runs' figures and never "Close call"; an old server's row without `phase`
// still parses as running. CR-1061's two-run row against mocked routes, as the first spec.
import { expect, test, type Page } from "@playwright/test";
import { simulation } from "../test/simulate-api";
import { evaluating } from "../test/simulate-evaluating";
import { twoRuns } from "../test/simulate-two-runs";
import { stageAt } from "../test/stage";
import { noAxeViolations } from "./fixtures/shots";
import { approveWorld, mockApprove, simWorld } from "./fixtures/approve";
import { openTwo } from "./fixtures/two-runs";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const URL = "/requests/?cr=CR-1061&tab=simulate";
const EVALUATING =
  "Two runs · agree on 15 of 18 results · the evaluator is choosing which run to use";
const STAGE = stageAt({
  step: "simulate",
  state: "running",
  label: "PROTOLAB is evaluating which run to pick",
  detail: "Both runs finished · they agree on 15 of 18 results",
  agent: "PROTOLAB",
  since: "2026-11-15T14:30:00Z",
});
const CLOCK = new Date("2026-11-15T14:36:20Z");
const FORBIDDEN = /approve|keep|try (it|your own)|evaluation|remove/i;

async function open(page: Page, url = URL) {
  await page.clock.setFixedTime(CLOCK);
  await openTwo(page, url, { evaluating: Infinity, crStage: STAGE });
  await expect(page.getByRole("heading", { name: EVALUATING })).toBeVisible();
}

/** Every control a keyboard reaches on the page, by its accessible name, Tab by Tab. */
async function tabStops(page: Page, max = 400): Promise<string[]> {
  await page.locator("body").focus();
  const seen: string[] = [];
  let first: string | null = null;
  for (let i = 0; i < max; i++) {
    await page.keyboard.press("Tab");
    const stop = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      if (!el || el === document.body) return null;
      const path = [el.tagName, el.id, el.getAttribute("href") ?? ""].join("|");
      const name =
        el.getAttribute("aria-label") ?? el.textContent.replace(/\s+/g, " ").trim().slice(0, 120);
      return { path: `${path}|${name}`, name };
    });
    if (!stop) continue;
    if (stop.path === first) break; // wrapped around
    first ??= stop.path;
    seen.push(stop.name);
  }
  return seen;
}

test("by keyboard: no Approve, Keep, Try your own or Evaluation is ever focused", async ({
  page,
}) => {
  await open(page);
  const stops = await tabStops(page);
  expect(stops.length).toBeGreaterThan(5); // the sweep reached the page
  expect(stops.filter((s) => FORBIDDEN.test(s))).toEqual([]);
});

for (const query of ["&view=evaluation", "&view=evaluation&run=2", "#approve", "#try"])
  test(`by URL (${query}): still the provisional Combined view, nothing to approve`, async ({
    page,
  }) => {
    await open(page, `${URL}${query}`);
    await expect(page.getByRole("tab", { name: /Evaluation/ })).toHaveCount(0);
    await expect(page.getByRole("tab", { name: /Combined/ })).toHaveCount(0); // no view switch
    await expect(page.getByRole("button", { name: /Approve|Keep/ })).toHaveCount(0);
    await expect(page.getByRole("region", { name: /^(Approve|Try your own)/ })).toHaveCount(0);
    await expect(page.getByText("Provisional", { exact: true }).first()).toBeVisible();
    await noAxeViolations(page);
  });

test("each system card marks Picked, The rule and Change Provisional; the flow too", async ({
  page,
}) => {
  await open(page);
  const cards = page.locator("article[aria-labelledby]").filter({ has: page.locator("h5") });
  const n = await cards.count();
  expect(n).toBeGreaterThan(0);
  for (let i = 0; i < n; i++) {
    const card = cards.nth(i);
    // the header's note, Picked, The rule (Today) and Change
    await expect(card.getByText("Provisional", { exact: true })).toHaveCount(4);
    await expect(card.getByText(/for now/)).toBeVisible(); // code's pick, not the evaluator's
  }
  const flow = page.locator("section").filter({ hasText: /^Code path|^The code path|^Flow/ });
  if (await flow.count())
    await expect(flow.first().getByText("Provisional", { exact: true }).first()).toBeVisible();
});

test("a cell the runs differ on shows both runs' figures, never Close call", async ({ page }) => {
  await open(page);
  const choosing = page.getByText("The evaluator is choosing", { exact: true });
  await expect(choosing.first()).toBeVisible();
  const row = page.locator("tr").filter({ has: choosing.first() });
  await expect(row.getByText(/Run\s1/).first()).toBeVisible();
  await expect(row.getByText(/Run\s2/).first()).toBeVisible();
  await expect(page.getByText(/Close call/)).toHaveCount(0);
});

test("an old server's running row, no phase, still parses and reads as running", async ({
  page,
}) => {
  await page.clock.setFixedTime(CLOCK);
  const w = simWorld({ twoRun: "ok", evaluating: Infinity, crStage: STAGE });
  await mockApprove(page, w, approveWorld());
  let stripped = 0;
  // Registered last, so it runs first: the mock's own row, with `phase` taken out.
  await page.route("**/api/crs/CR-1061/simulation*", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const { phase, ...old } = evaluating(twoRuns(simulation(w), "noeval"));
    expect(phase).toBe("evaluating");
    stripped++;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(old),
    });
  });
  await page.goto(URL);
  await expect.poll(() => stripped).toBeGreaterThan(0);
  // Without `phase`, the row is a plain running one: the drafting card, no provisional results.
  await expect(page.getByText(/PROTOLAB is (simulating|drafting)/).first()).toBeVisible();
  await expect(page.getByText(/couldn't|went wrong|error/i)).toHaveCount(0);
  await expect(page.getByRole("heading", { name: EVALUATING })).toHaveCount(0);
  // As before §12.15: a running row's approve card waits, its button disabled.
  for (const button of await page.getByRole("button", { name: /^Approve/ }).all())
    await expect(button).toBeDisabled();
  await noAxeViolations(page);
});
