// ADR 0015 QA: what contract-memory.spec.ts leaves out. The Contract page's signer reasons ("Was S3
// in CR-1042 v2", the signers' meta line), the Sign card's why with its amber line, the Approve
// note, keyboard-only paths (See them, Show them, the hold's confirm) and the inherited table's
// shared column edges at 1440, 880 and 390. Mocked API routes (PRD 12 §9), synthetic only.
import { expect, test, type Page } from "@playwright/test";
import { approveWorld, mockApprove, simWorld } from "./fixtures/approve";
import { contractWorld, mockContract } from "./fixtures/contract";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const SIMULATE = "/requests/?cr=CR-1061&tab=simulate";
const CONTRACT = "/requests/contract/?cr=CR-1061";
const MAX_TABS = 80;
const REASON = "Signed CR-1042's contract v2, which changes on I-03 and I-04";

/** Press Tab until the focused element's label (its aria-label, else its text) holds `name`, at
 * most `MAX_TABS` presses: a keyboard-only path. */
async function tabTo(page: Page, name: string, exact = false) {
  for (let i = 0; i < MAX_TABS; i++) {
    await page.keyboard.press("Tab");
    const label = await page.evaluate(() => {
      const el = document.activeElement;
      return (el?.getAttribute("aria-label") ?? el?.textContent ?? "").trim();
    });
    if (exact ? label === name : label.includes(name)) return;
  }
  throw new Error(`${name} is never reached by Tab`);
}

test("the Contract page says why each of the parent's signers signs", async ({ page }) => {
  await mockContract(page, contractWorld({ memory: "follows" }));
  await page.goto(CONTRACT);
  await expect(page.getByText("Changes CR-1042's contract v2").first()).toBeVisible();
  await expect(page.getByText("Was S3 in CR-1042 v2").first()).toBeVisible();
  await expect(page.getByText("Was S7 in CR-1042 v2").first()).toBeVisible();
  await expect(page.getByText(REASON).first()).toBeVisible();
  const sign = page
    .locator("p")
    .filter({ hasText: /^Why Finance signs:/ })
    .first();
  await expect(sign).toHaveText(
    "Why Finance signs: you signed CR-1042's contract v2, and this contract changes 2 of its scenarios for ERPNext.",
  );
  await expect(
    page.getByText("I-04 changes, and none of this request's decisions explains it."),
  ).toBeVisible();
  await noAxeViolations(page);
});

test("a parent approved alone says so and gives nobody a reason", async ({ page }) => {
  await mockContract(page, contractWorld({ memory: "alone" }));
  await page.goto(CONTRACT);
  await expect(page.getByText(/approved by its requester alone/).first()).toBeVisible();
  await expect(page.getByText(REASON)).toHaveCount(0);
  await expect(page.getByText(/^Why .* signs:/)).toHaveCount(0);
  await noAxeViolations(page);
});

test("Simulate's Approve note lists what CR-1042 signed that changes", async ({ page }) => {
  await mockApprove(page, simWorld({ inherited: "mixed" }), approveWorld());
  await page.goto(SIMULATE);
  await expect(page.getByText("2 scenarios CR-1042 signed change.").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve the behaviour" }).last()).toBeEnabled();
});

test("keyboard only: See them reaches the inherited card", async ({ page }) => {
  await mockApprove(page, simWorld({ inherited: "mixed" }), approveWorld());
  await page.goto(SIMULATE);
  await expect(page.getByText("From CR-1042's contract v2").first()).toBeVisible();
  await tabTo(page, "See the cases from CR-1042");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "From CR-1042's contract v2" })).toBeFocused();
});

test("keyboard only: Show them and Hide the same toggle in place", async ({ page }) => {
  await mockContract(page, contractWorld({ memory: "follows" }));
  await page.goto(CONTRACT);
  await expect(page.getByText("Changes CR-1042's contract v2").first()).toBeVisible();
  await tabTo(page, "Show them", true);
  await page.keyboard.press("Enter");
  await expect(page.getByText(/^I-01 · /)).toBeVisible();
  const hide = page.getByRole("button", { name: "Hide the same" });
  await expect(hide).toBeFocused();
  await page.keyboard.press("Space");
  await expect(page.getByText(/^I-01 · /)).toHaveCount(0);
});

test("keyboard only: the hold's Run again, Escape back, Enter posts", async ({ page }) => {
  const world = contractWorld({ memory: "held", user: "sofia.lindqvist", canRerun: true });
  await mockContract(page, world);
  await page.goto(CONTRACT);
  await expect(page.getByText("CR-1058 was approved since you simulated").first()).toBeVisible();
  await tabTo(page, "Run again", true);
  await page.keyboard.press("Enter");
  const confirm = page.getByRole("group", { name: /^Run PROTOLAB again\?/ });
  await expect(confirm.getByRole("button", { name: "Run again" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Run again" })).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("status").filter({ hasText: "Running PROTOLAB again" }),
  ).toBeAttached();
  expect(world.reruns).toBe(1);
});

for (const size of [
  { width: 1440, height: 900 },
  { width: 880, height: 900 },
  { width: 390, height: 844 },
]) {
  test(`the inherited table's columns share their edges at ${String(size.width)}`, async ({
    page,
  }) => {
    await page.setViewportSize(size);
    await mockApprove(page, simWorld({ inherited: "mixed" }), approveWorld());
    await page.goto(SIMULATE);
    const table = page.getByRole("table", { name: /^Scenarios from CR-1042's contract v2/ });
    await expect(table).toBeVisible();
    const rows = await table
      .locator("tbody tr:has(td)") // group headings span the table; at 390 the rows stack as cards
      .evaluateAll((trs) =>
        trs.map((r) => [...r.children].map((c) => Math.round(c.getBoundingClientRect().left))),
      );
    const widest = Math.max(...rows.map((r) => r.length));
    const full = rows.filter((r) => r.length === widest);
    expect(full.length).toBeGreaterThan(1);
    for (const r of full) expect(r).toEqual(full[0]);
    for (const r of rows.filter((x) => x.length < widest)) expect(r[0]).toEqual(full[0]?.[0]); // a spanning row still starts on the first edge
  });
}
