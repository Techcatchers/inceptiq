// For you's close-call question (ADR 0012 §12.8),
// against mocked API routes (PRD 12 §9):
// the requester's card at 1440, 880 and 390 with axe at 0 violations and no overflow on the phone, Run
// 2's reading chosen, then the footer's link to Simulate. SHOTS_DIR saves a full-page screenshot.
import { expect, test } from "@playwright/test";
import { CLOSE_CALL } from "../test/close-call";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

const serveCloseCall = (page: Parameters<typeof mockRequests>[0]) =>
  page.route("**/api/crs/CR-1042/for-you", (route) =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        acting_as: "requirement owner",
        cards: [{ kind: "question", question: CLOSE_CALL }],
      }),
    }),
  );

for (const size of WIDTHS) {
  test(`the close call at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await mockRequests(page, crWorld({ stage: "awaiting" }));
    await serveCloseCall(page);
    await page.goto("/requests/?cr=CR-1042");
    await expect(page.getByText("A close call between PROTOLAB's two runs.")).toBeVisible();
    await page.getByText("Run 2's reading", { exact: true }).click();
    await expect(page.getByRole("radio", { name: /^Run 2's reading/ })).toBeChecked();
    await noAxeViolations(page);
    if (size.width < 400) {
      const overflows = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(overflows, "the close call overflows horizontally at 390").toBe(false);
    }
    const dir = process.env.SHOTS_DIR;
    if (dir)
      await page.screenshot({ path: `${dir}/foryou-close-call-${size.label}.png`, fullPage: true });
  });
}

test("the close call's footer opens both runs' scores on Simulate's Evaluation", async ({
  page,
}) => {
  await mockRequests(page, crWorld({ stage: "awaiting" }));
  await serveCloseCall(page);
  await page.goto("/requests/?cr=CR-1042");
  await expect(page.getByText(/Asked you, the requester/)).toBeVisible();
  await page
    .getByText(/Asked you, the requester/)
    .getByRole("link", { name: "Simulate" })
    .click();
  await expect(page).toHaveURL(/[?&]tab=simulate&view=evaluation#e-erpnext$/);
});
