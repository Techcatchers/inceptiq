// How the change flows on CR-1061's Simulate tab, against
// mocked API routes typed from the schema (PRD 12 §9): the view switch in the URL with the arrow
// keys; a decision's popover, Esc and focus back to its tag; a code path row's rule-step link focusing
// the step; View the draft; Trace one scenario in the URL; and the code path's shared columns.
import { expect, test, type Page } from "@playwright/test";
import { approveWorld, mockApprove, simWorld, type SimWorld } from "./fixtures/approve";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const URL = "/requests/?cr=CR-1061&tab=simulate";

async function open(page: Page, url: string, world: Partial<SimWorld> = {}) {
  await mockApprove(page, simWorld(world), approveWorld());
  await page.goto(url);
  await expect(page.getByRole("heading", { name: "How the change flows" })).toBeVisible();
}

test("the switch keeps The code path in the URL; the arrow keys move between the views", async ({
  page,
}) => {
  await open(page, URL);
  const rule = page.getByRole("tab", { name: "The rule" });
  await expect(rule).toHaveAttribute("aria-selected", "true");
  // The switch sits at the header's right, its own width, not across the card.
  const width = await page
    .getByRole("tablist", { name: "Show the flow as" })
    .evaluate((el) => el.getBoundingClientRect().width);
  expect(width).toBeLessThan(320);
  await page.getByRole("tab", { name: "The code path" }).click();
  await expect(page).toHaveURL(/flow=code/);
  await expect(
    page.getByRole("table", { name: "ERPNext's code path, in call order" }),
  ).toBeVisible();
  await page.keyboard.press("ArrowLeft");
  await expect(rule).toBeFocused();
  await expect(page).not.toHaveURL(/flow=/);
  await expect(page.locator("#rule-erp-a1")).toBeVisible();
});

test("a decision opens in a popover; Esc closes it and returns focus to the tag", async ({
  page,
}) => {
  await open(page, URL);
  const tag = page
    .locator("#rule-erp-a1")
    .getByRole("button", { name: "D1: A customer with at least one earlier paid order." });
  await tag.click();
  const pop = page.getByRole("dialog", { name: "D1" });
  await expect(pop).toContainText("Who counts as a repeat customer?");
  await expect(pop.getByRole("button", { name: "Close" })).toBeFocused();
  await noAxeViolations(page);
  await page.keyboard.press("Escape");
  await expect(pop).toBeHidden();
  await expect(tag).toBeFocused();
});

test("a code path row's rule-step link switches to The rule and focuses that step", async ({
  page,
}) => {
  await open(page, `${URL}&flow=code`);
  const table = page.getByRole("table", { name: "ERPNext's code path, in call order" });
  await table.getByRole("button", { name: "Rule step 1, after the change" }).first().click();
  await expect(page).not.toHaveURL(/flow=/);
  await expect(page.locator("#rule-erp-a1")).toBeFocused();
});

test("View the draft opens the system's change and moves focus to its row", async ({ page }) => {
  await open(page, `${URL}&flow=code`);
  await page.getByRole("button", { name: "View the draft" }).first().click();
  await expect(page).toHaveURL(/code=erp/);
  await expect(page.locator("#system-erp")).toBeFocused();
  await expect(page.getByRole("region", { name: /^Code patch for ERPNext/ })).toBeVisible();
});

test("Trace one scenario opens closed, keeps its scenario in the URL, and says where a system didn't run", async ({
  page,
}) => {
  await open(page, URL);
  const toggle = page.getByRole("button", { name: "Trace one scenario" });
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await toggle.click();
  await expect(page).toHaveURL(/trace=S5/);
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  await page.getByLabel("Scenario").selectOption("S11");
  await expect(page).toHaveURL(/trace=S11/);
  await expect(
    page.getByText("This scenario didn't run for IQ Revenue Plan, so there's no trace."),
  ).toBeVisible();
  await noAxeViolations(page);
});

for (const width of [1440, 880])
  test(`the code path's columns start at one x down the table, the head row too, at ${String(width)}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await open(page, `${URL}&flow=code`);
    const table = page.getByRole("table", { name: "ERPNext's code path, in call order" });
    const rows = table.getByRole("row");
    // The head row, then three functions; the last has no After link, so its cell is shorter.
    await expect(rows).toHaveCount(4);
    await expect(rows.nth(0).getByRole("columnheader")).toHaveCount(3);
    await expect(rows.nth(3).getByRole("button", { name: /after the change$/ })).toHaveCount(0);
    const lefts = await rows.evaluateAll((all) =>
      all.map((r) =>
        [...r.children]
          .filter((c) => getComputedStyle(c).display !== "none")
          .map((c) => Math.round(c.getBoundingClientRect().left)),
      ),
    );
    expect(lefts[0]).toHaveLength(3);
    for (const row of lefts) expect(row).toEqual(lefts[0]);
  });
