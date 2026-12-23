// Rename project: in place on the Business profile's People card, admins
// only, on mocked API routes (PRD 12 §9). Home's headline follows the new name. Axe at 0 violations
// at 1440 and 390, where the field and its buttons stack and nothing overflows.
import { expect, test, type Page } from "@playwright/test";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const PROFILE = "/settings/profile/";

async function noOverflow(page: Page) {
  const overflows = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflows).toBe(false);
}

async function shot(page: Page, name: string) {
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/rename-${name}.png`, fullPage: true });
}

test("renames the project in place, and Home's headline follows", async ({ page }) => {
  await mockRequests(page, crWorld({}));
  await page.goto(PROFILE);
  await expect(page.getByRole("heading", { name: "People in Commission FY27" })).toBeVisible();
  await shot(page, "closed-1440");
  await page.getByRole("button", { name: "Rename Commission FY27" }).click();
  const field = page.getByRole("textbox", { name: "Project name" });
  await expect(field).toBeFocused();
  await expect(field).toHaveValue("Commission FY27");
  await noAxeViolations(page);
  await shot(page, "open-1440");
  await field.fill("Comp plan FY28");
  await field.press("Enter");
  await expect(page.getByRole("heading", { name: "People in Comp plan FY28" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Rename Comp plan FY28" })).toBeFocused();
  await expect(page.getByText("Renamed to Comp plan FY28")).toBeAttached();
  await noAxeViolations(page);
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Project: Comp plan FY28, change" })).toBeVisible();
});

test("at 390 it fits with 0 axe violations, and Esc puts the name back", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockRequests(page, crWorld({}));
  await page.goto(PROFILE);
  await expect(page.getByRole("heading", { name: "People in Commission FY27" })).toBeVisible();
  await noAxeViolations(page);
  await shot(page, "closed-390");
  await page.getByRole("button", { name: "Rename Commission FY27" }).click();
  const field = page.getByRole("textbox", { name: "Project name" });
  await field.fill("");
  await field.press("Enter");
  await expect(page.getByText("Enter a name for the project.")).toHaveAttribute("role", "alert");
  await noAxeViolations(page);
  await noOverflow(page);
  await shot(page, "error-390");
  await field.press("Escape");
  await expect(page.getByRole("heading", { name: "People in Commission FY27" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Rename Commission FY27" })).toBeFocused();
});
