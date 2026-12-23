// Simulate's Evaluation view on a two-run row,
// for CR-1061 against mocked API routes: the switch sets &view=evaluation; each system's
// table has its sections in the API's order with Higher on the higher cell and the order flip read in
// its row header; coverage marks who wrote each case and the duplicate; at 390 the run filter shows,
// hides the other run's cells, sets &run=2 and stays in view; the states' Evaluation; See both runs'
// scores; and the Contract page's How the figures were chosen. Screens and axe are in
// simulate-combined.spec.ts.
import { expect, test } from "@playwright/test";
import { contractWorld, mockContract } from "./fixtures/contract";
import { noAxeViolations } from "./fixtures/shots";
import { openTwo } from "./fixtures/two-runs";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const URL = "/requests/?cr=CR-1061&tab=simulate";

test("Evaluation sets view=evaluation and scores each system's sections in order", async ({
  page,
}) => {
  await openTwo(page, URL);
  await page.getByRole("tab", { name: "Evaluation" }).click();
  await expect(page).toHaveURL(/view=evaluation/);
  const nav = page.getByRole("navigation", { name: "Sections on this view" });
  await expect(nav.getByRole("link")).toHaveText(["Summary", "Scores", "Systems2", "Coverage"]);
  const erp = page.getByRole("table", { name: "ERPNext: each section's score for each run" });
  // The table's own row headers, not the edge-case mini tables' inside its cells.
  await expect(erp.locator(':scope > tbody > tr > th[role="rowheader"]')).toHaveText([
    /^Code checks/,
    /^Logic/,
    /^Params/,
    /^Edge cases/,
    /^Explanation/,
  ]);
  const logic = erp.getByRole("row", { name: /^Logic/ });
  await expect(logic.getByRole("rowheader")).toContainText("→ Run 2 higher");
  await expect(logic.getByRole("cell").nth(1)).toContainText("Higher");
  await expect(logic.getByRole("cell").first()).not.toContainText("Higher");
  const plan = page.getByRole("table", {
    name: "IQ Revenue Plan: each section's score for each run",
  });
  await expect(plan.getByRole("row", { name: /^Logic/ }).getByRole("rowheader")).toContainText(
    "Tie · the score changed with the order",
  );
  await expect(page.getByText("Overall: Run 2 scored higher")).toBeVisible();
});

test("coverage marks who wrote each case, and the duplicate isn't in Combined", async ({
  page,
}) => {
  await openTwo(page, `${URL}&view=evaluation`);
  const coverage = page.getByRole("table", { name: /whether it adds coverage/ });
  await expect(coverage.getByRole("row", { name: /^S1 · / })).toContainText("Run 1's case");
  const dup = coverage.getByRole("row", { name: /^R2-03 · / });
  await expect(dup).toContainText("Run 2's case");
  await expect(dup).toContainText("Repeats S1");
  await expect(dup).toContainText("No: a duplicate with the same results");
});

test("See both runs' scores opens Evaluation at that system", async ({ page }) => {
  await openTwo(page, URL);
  const erp = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: "ERPNext" }) });
  await erp.getByRole("button", { name: "See both runs' scores" }).click();
  await expect(page).toHaveURL(/view=evaluation/);
  await expect(page.getByRole("heading", { name: "ERPNext", level: 4 })).toBeFocused();
});

test("at 390 the run filter shows one run's cells, sets run=2 and stays in view", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openTwo(page, `${URL}&view=evaluation`);
  const filter = page.getByRole("group", { name: "Show the scores of" });
  const two = filter.getByRole("button", { name: /^Run 2/ });
  await expect(filter.getByRole("button", { name: /^Run 1/ })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await two.click();
  await expect(two).toHaveAttribute("aria-pressed", "true");
  await expect(page).toHaveURL(/run=2/);
  const logic = page
    .getByRole("table", { name: "ERPNext: each section's score for each run" })
    .getByRole("row", { name: /^Logic/ });
  // A hidden cell leaves the accessibility tree, so the cells are read by position.
  await expect(logic.locator(":scope > td").first()).toBeHidden();
  await expect(logic.locator(":scope > td").nth(1)).toBeVisible();
  await page.evaluate(() => {
    window.scrollTo(0, 2500);
  });
  await expect(filter).toBeInViewport();
  const top = await filter.evaluate((el) => el.getBoundingClientRect().top);
  expect(top).toBeLessThan(100);
});

test("with no scores, every score and pick hides, and each run's work stays", async ({ page }) => {
  await openTwo(page, `${URL}&view=evaluation`, { twoRun: "noeval" });
  await expect(page.getByText("The evaluator's scoring didn't come back.").first()).toBeVisible();
  const erp = page.getByRole("table", { name: "ERPNext: each section's score for each run" });
  await expect(erp.getByText("Not scored").first()).toBeVisible();
  await expect(erp.getByText("Higher")).toHaveCount(0);
  await expect(erp.getByText("4 of 4 passed").first()).toBeVisible();
});

test("one run shows its column alone, with nothing to score", async ({ page }) => {
  await openTwo(page, `${URL}&view=evaluation`, { twoRun: "one" });
  const erp = page.getByRole("table", { name: "ERPNext: each section's score for each run" });
  await expect(erp.getByRole("columnheader")).toHaveText(["Section", /^Run 1/]);
  await expect(erp).toContainText("Nothing to score: only Run 1 passed.");
});

test("a refused run names its gate, and that system's scores collapse", async ({ page }) => {
  await openTwo(page, `${URL}&view=evaluation`, { twoRun: "refused" });
  const erp = page.getByRole("table", { name: "ERPNext: each section's score for each run" });
  await expect(erp).toContainText("Refused: out for ERPNext.");
  await expect(erp).toContainText("Not scored: only one run passed the checks for ERPNext.");
});

test("the Contract page says how each system's figures were chosen", async ({ page }) => {
  await mockContract(page, contractWorld({ twoRun: true }));
  await page.goto("/requests/contract/?cr=CR-1061");
  const card = page.getByRole("heading", { name: "How the figures were chosen" });
  await expect(card).toBeVisible();
  const table = page.getByRole("table", { name: /how it was chosen/ });
  await expect(table.getByRole("row", { name: /^ERPNext/ })).toContainText(
    "Runs differed · the evaluator",
  );
  await expect(table.getByRole("row", { name: /^IQ Revenue Plan/ })).toContainText(
    "Close call: the runs read it differently and nobody chose",
  );
  // The header names the picks, never k = 3's majority.
  await expect(
    page.getByText(
      /^SIM-0007 · each system from its picked run · code c91f3a0 · 9 of 11 results agree, 1 left out$/,
    ),
  ).toBeVisible();
  await expect(page.getByText(/runs' majority/)).toHaveCount(0);
  for (const name of ["Claude", "Gemini", "Opus", "Sonnet"])
    await expect(page.getByRole("list", { name: "The runs" })).not.toContainText(name);
});

for (const [label, width] of [
  ["1440", 1440],
  ["880", 880],
  ["390", 390],
] as const) {
  test(`the contract's picks at ${label}: 0 axe violations`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await mockContract(page, contractWorld({ twoRun: true }));
    await page.goto("/requests/contract/?cr=CR-1061");
    await expect(page.getByRole("heading", { name: "How the figures were chosen" })).toBeVisible();
    await noAxeViolations(page);
    const dir = process.env.SHOTS_DIR;
    if (dir) {
      const card = page.getByRole("heading", { name: "How the figures were chosen" });
      await card.scrollIntoViewIfNeeded();
      await page.screenshot({ path: `${dir}/c8-contract-picks-${label}.png`, fullPage: true });
    }
  });
}
