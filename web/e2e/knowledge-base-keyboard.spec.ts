// The Knowledge base by keyboard alone (ADR 0017 §9; PRD 12 §13): the tabs with the arrow keys, Home
// and End, the URL following; the Kind popover opened, moved and chosen with focus back on its button;
// the Retire dialog holding focus until Esc gives it back; a Neighbourhood node opened with Enter, and
// the browser's Back returning to the entry; and an editor, like a viewer, with no menu entry and the 403
// card. Synthetic fixtures (PRD 12 §9), no mouse.
import { expect, test, type Page } from "@playwright/test";
import { mockApi } from "./fixtures/app-screens";
import { mockKb } from "./fixtures/knowledge";
import { noAxeViolations, tabTo } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

async function open(page: Page, url: string) {
  await mockApi(page);
  await mockKb(page);
  await page.goto(url);
}

test("the tabs move with the arrow keys, Home and End, and the URL follows", async ({ page }) => {
  await open(page, "/knowledge/");
  const sources = page.getByRole("tab", { name: /^Sources/ });
  await tabTo(page, sources, 40);
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: /^Browse/ })).toBeFocused();
  await expect(page).toHaveURL(/tab=browse/);
  await page.keyboard.press("End");
  await expect(page.getByRole("tab", { name: /^Contracts/ })).toBeFocused();
  await expect(page).toHaveURL(/tab=contracts/);
  await page.keyboard.press("Home");
  await expect(sources).toBeFocused();
  await expect(page).not.toHaveURL(/tab=/);
});

test("the Kind popover opens, moves and chooses by keyboard, and Esc gives focus back", async ({
  page,
}) => {
  await open(page, "/knowledge/?tab=browse");
  const kind = page.getByRole("button", { name: /^Kind:/ });
  await tabTo(page, kind, 40);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("option", { name: /All kinds/ })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("listbox", { name: "Kind" })).toBeHidden();
  await expect(kind).toBeFocused();

  await page.keyboard.press("Enter");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("listbox", { name: "Kind" })).toBeHidden();
  await expect(page).toHaveURL(/kind=/);
  await expect(page.getByRole("button", { name: /^Kind:/ })).not.toHaveText(/All kinds/);
  await expect(page.getByRole("button", { name: /^Kind:/ })).toBeFocused();
});

test("the Retire dialog keeps focus inside it, and Esc returns it to Retire", async ({ page }) => {
  await open(page, "/knowledge/?decision=D-0142");
  const retire = page.getByRole("button", { name: "Retire", exact: true });
  await tabTo(page, retire, 60);
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Retire D-0142?" });
  await expect(dialog.getByRole("button", { name: "Keep it" })).toBeFocused();
  for (let i = 0; i < 8; i++) {
    await page.keyboard.press("Tab");
    expect(await dialog.evaluate((d) => d.contains(document.activeElement))).toBe(true);
  }
  await noAxeViolations(page);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(retire).toBeFocused();
});

test("a Neighbourhood node opens with Enter, and Back returns to the entry", async ({ page }) => {
  await open(page, "/knowledge/?node=13835");
  await expect(page.getByRole("heading", { level: 1, name: "calculate_commission" })).toBeVisible();
  const canvas = page.getByRole("group", { name: "Links in and out of calculate_commission" });
  const node = canvas.getByRole("link", {
    name: /^SellingController contains calculate_commission/,
  });
  await tabTo(page, node, 80);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "SellingController" })).toBeFocused();
  await page.goBack();
  await expect(page).toHaveURL(/node=13835/);
  await expect(page.getByRole("heading", { level: 1, name: "calculate_commission" })).toBeVisible();
});

test("an editor has no menu entry either, and the URL gives the For admins only card", async ({
  page,
}) => {
  await mockApi(page, { status: { user: "sofia", role: "editor" } });
  await mockKb(page, { forbidden: true });
  await page.goto("/");
  await page.getByRole("button", { name: /^Account:/ }).press("Enter");
  await expect(page.getByRole("menuitem", { name: "Sign out" })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: "Knowledge base" })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page.goto("/knowledge/?tab=decisions");
  await expect(page.getByText("For admins only")).toBeVisible();
  await noAxeViolations(page);
});
