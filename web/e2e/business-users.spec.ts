// Business users (ADR 0014): the
// people page and the New project dialog, on mocked API routes (PRD 12 §9). Axe at 0 violations at
// 1440 and 390, where the dialog is a full-screen sheet and nothing overflows.
import { expect, test, type Page } from "@playwright/test";
import { mockApi } from "./fixtures/app-screens";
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

/** Axe once the dialog's entrance has finished: mid-fade, colours blend with the scrim. */
async function settledAxe(page: Page) {
  await expect(page.locator('[data-entering="true"]')).toHaveCount(0);
  await noAxeViolations(page);
}

async function shot(page: Page, name: string) {
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/bu-${name}.png`, fullPage: true });
}

test.describe("the people page", () => {
  test("shows the project's people by name, with the one no-sign-off notice", async ({ page }) => {
    await mockApi(page);
    await page.goto(PROFILE);
    await expect(page.getByRole("heading", { name: "People in Commission FY27" })).toBeVisible();
    const notice = page.getByRole("region", { name: "Departments with nobody who signs off" });
    await expect(notice).toContainText("HR & Legal has nobody who signs off");
    await expect(page.getByText("comp-fy27")).toHaveCount(0);
    await settledAxe(page);
    await shot(page, "people-1440");
  });

  test("adds a person with two departments, one signing off, and creates one in place", async ({
    page,
  }) => {
    await mockApi(page);
    await page.goto(PROFILE);
    await page.getByRole("button", { name: "Add a person" }).click();
    const dialog = page.getByRole("dialog", { name: "Add a person to Commission FY27" });
    const login = dialog.getByRole("combobox", { name: "Username or email" });
    await expect(login).toBeFocused();
    await login.fill("helen.strand");
    await login.press("Tab");
    await dialog.getByRole("checkbox", { name: /^IT/ }).check();
    await dialog.getByRole("checkbox", { name: /^Finance/ }).check();
    // The switch's input is visually hidden; a person presses its label.
    await dialog
      .getByRole("listitem")
      .filter({ hasText: /^IT/ })
      .locator('[data-slot="switch-control"]')
      .click();
    await expect(dialog.getByRole("switch", { name: "Signs off for IT" })).toBeChecked();
    await dialog.getByRole("button", { name: "Create department" }).click();
    const field = dialog.getByRole("textbox", { name: "New department" });
    await field.fill("Revenue Operations");
    await field.press("Enter");
    await expect(dialog.getByRole("checkbox", { name: /^Revenue Operations/ })).toBeFocused();
    await expect(dialog.getByRole("checkbox", { name: /^Revenue Operations/ })).toBeChecked();
    await settledAxe(page);
    await shot(page, "add-filled-1440");
    await dialog.getByRole("button", { name: "Add person" }).click();
    await expect(dialog).toHaveCount(0);
    const row = page.getByRole("row", { name: /Helen Strand/ });
    await expect(row).toContainText("ITSigns off");
    await expect(row).toContainText("Revenue Operations");
    await expect(page.getByText("Added helen.strand to Commission FY27.")).toBeAttached();
  });

  test("a duplicate leads to Edit instead; edit, then remove with the confirm", async ({
    page,
  }) => {
    await mockApi(page);
    await page.goto(PROFILE);
    await page.getByRole("button", { name: "Add a person" }).click();
    const add = page.getByRole("dialog", { name: "Add a person to Commission FY27" });
    await add.getByRole("combobox", { name: "Username or email" }).fill("aisha.karim");
    await add.getByRole("combobox", { name: "Username or email" }).press("Tab");
    await add.getByRole("checkbox", { name: /^Finance/ }).check();
    await add.getByRole("button", { name: "Add person" }).click();
    await expect(add.getByText("Aisha Karim is already in Commission FY27.")).toBeVisible();
    await add.getByRole("button", { name: "Edit Aisha instead" }).click();
    const edit = page.getByRole("dialog", { name: "Edit Aisha Karim" });
    await expect(edit.getByRole("heading", { name: "Edit Aisha Karim" })).toBeFocused();
    // The switch's input is visually hidden; a person presses its track.
    await edit
      .getByRole("listitem")
      .filter({ hasText: "Sales Operations" })
      .locator('[data-slot="switch-control"]')
      .click();
    await expect(edit).toContainText("Nobody else signs off for Sales Operations.");
    await edit.getByRole("button", { name: "Remove from Commission FY27" }).click();
    await expect(edit).toContainText(
      "Sales Operations will have nobody who signs off, so its questions go back to the requester.",
    );
    await expect(edit.getByRole("button", { name: "Close" })).toHaveCount(0);
    await settledAxe(page);
    await shot(page, "remove-1440");
    await edit.getByRole("button", { name: "Remove Aisha" }).click();
    await expect(edit).toHaveCount(0);
    await expect(page.getByRole("row", { name: /Aisha Karim/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Add a person" })).toBeFocused();
  });

  test("at 390 the dialog is a full-screen sheet, with 0 axe violations", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await mockApi(page);
    await page.goto(PROFILE);
    await expect(page.getByRole("heading", { name: "People in Commission FY27" })).toBeVisible();
    await settledAxe(page);
    await noOverflow(page);
    await shot(page, "people-390");
    await page.getByRole("button", { name: "Edit Joel Mensah" }).first().click();
    const dialog = page.getByRole("dialog", { name: "Edit Joel Mensah" });
    const box = await dialog.boundingBox();
    expect(box?.width).toBeGreaterThanOrEqual(389);
    await settledAxe(page);
    await shot(page, "edit-390");
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
  });
});

test.describe("New project", () => {
  test("refuses a duplicate name, then creates one, switches to it and focuses Add a person", async ({
    page,
  }) => {
    await mockRequests(page, crWorld({}));
    await page.goto("/");
    const trigger = page.getByRole("button", { name: "Project: Commission FY27, change" });
    await trigger.click();
    await page.getByRole("button", { name: "New project" }).click();
    const dialog = page.getByRole("dialog", { name: "New project" });
    const name = dialog.getByRole("textbox", { name: "Name" });
    await expect(name).toBeFocused();
    await name.fill("commission fy27");
    await name.press("Enter");
    await expect(
      dialog.getByText("There's already a project called Commission FY27. Choose another name."),
    ).toBeVisible();
    await expect(name).toHaveAttribute("aria-invalid", "true");
    await settledAxe(page);
    await shot(page, "new-project-dup-1440");
    await name.fill("Comp plan FY28");
    await dialog.getByRole("button", { name: "Create project" }).click();
    await expect(page).toHaveURL(/\/settings\/profile\/$/);
    await expect(page.getByRole("heading", { name: "People in Comp plan FY28" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Add a person" })).toBeFocused();
    await page.getByRole("link", { name: /^Kestrel Components\s?: Home$/ }).click();
    await expect(
      page.getByRole("button", { name: "Project: Comp plan FY28, change" }),
    ).toBeVisible();
  });

  test("Esc returns focus to Home's project name; at 390 it fits with 0 axe violations", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await mockRequests(page, crWorld({}));
    await page.goto("/");
    const trigger = page.getByRole("button", { name: "Project: Commission FY27, change" });
    await trigger.click();
    await page.getByRole("button", { name: "New project" }).click();
    const dialog = page.getByRole("dialog", { name: "New project" });
    await expect(dialog.getByRole("textbox", { name: "Name" })).toBeFocused();
    await settledAxe(page);
    await noOverflow(page);
    await shot(page, "new-project-390");
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(trigger).toBeFocused();
  });
});
