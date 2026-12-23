// QA probes on top of jira-intake.spec.ts: keyboard-only paths, live-region announcements, the 60-s
// "still held" state through the real polling, an editor's read-only page, and overflow at 390 with
// long summaries and long JQL. Served from synthetic fixtures (PRD 12 §9).
import { expect, test, type Page } from "@playwright/test";
import {
  AS_EDITOR,
  HELD,
  INTEGRATIONS,
  JIRA,
  JIRA_INTEGRATION,
  mockApi,
  REQ,
  DISP,
  type Api,
} from "./fixtures/app-screens";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const integrations = [...INTEGRATIONS, JIRA_INTEGRATION];
const PAGE = "/integrations/?connection=con_jira";
const read = {
  status: "ok",
  finished_at: new Date(Date.now() - 20_000).toISOString(),
  issues: 142,
  components: 3,
};
const ON = { ...JIRA, sync: { resources: { [REQ]: read, [DISP]: read } } };
const LONG_WORD = "Q".repeat(180);
const LONG_JQL = `labels = inceptiq AND summary ~ "${"averyveryverylongsearchterm".repeat(8)}" ORDER BY created DESC`;
const LONG_HELD = HELD.map((h) => ({
  ...h,
  summary: `${h.summary} ${LONG_WORD}`,
  reporter_name: "Bartholomew Featherstonehaugh-Wetherby the Third",
}));
const api = (over: Partial<Api> = {}): Api => ({
  connections: [ON],
  integrations,
  held: HELD,
  ...over,
});
const overflows = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);

test.describe("Jira intake keyboard and announcements", () => {
  test("keyboard only: open the picker, choose by typing, save, then the heading has focus", async ({
    page,
  }) => {
    await mockApi(page, api());
    await page.goto(PAGE);
    const open = page.getByRole("button", { name: /Who is Lena B\./ });
    await expect(open).toBeVisible();
    await open.focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: "Lena B. in Jira is" });
    await expect(dialog.getByRole("searchbox", { name: "Filter people" })).toBeFocused();
    await page.keyboard.type("Lena");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Enter");
    await expect(dialog.getByRole("option", { name: /Lena Brandt/ })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await dialog.getByRole("button", { name: "This is Lena" }).focus();
    await page.keyboard.press("Enter");
    await expect(page.getByText("Releasing at the next check")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Jira Healthy", level: 1 })).toBeFocused();
    await expect(
      page.getByRole("status").filter({ hasText: "Saved. REQ-9 is released" }),
    ).toHaveCount(1);
    await noAxeViolations(page);
  });

  test("Esc closes the picker and gives focus back", async ({ page }) => {
    await mockApi(page, api());
    await page.goto(PAGE);
    await page.getByRole("button", { name: /Who is Lena B\./ }).click();
    await expect(page.getByRole("searchbox", { name: "Filter people" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Who is Lena B\./ })).toBeFocused();
  });

  test("the filter edit is reachable by keyboard, and the check result is announced politely", async ({
    page,
  }) => {
    await mockApi(page, api({ held: [] }));
    await page.route("**/api/projects/*/connections/con_jira", async (route) => {
      if (route.request().method() !== "PUT") return route.fallback();
      return route.fulfill({
        json: { ...ON, scope: { ...ON.scope, intake: { filter: "x", matches: 5 } } },
      });
    });
    await page.goto(PAGE);
    const edit = page.getByRole("button", { name: "Edit filter" });
    await edit.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("textbox", { name: "Filter (JQL)" })).toBeFocused();
    await page.getByRole("button", { name: "Check filter" }).focus();
    await page.keyboard.press("Enter");
    const live = page
      .locator("[role=status][aria-live=polite]")
      .filter({ hasText: "5 issues match today." });
    await expect(live).toHaveCount(1);
    await noAxeViolations(page);
  });

  test("still held after 60 s of real polling: the row says so and offers This is again", async ({
    page,
  }) => {
    await page.clock.install();
    await mockApi(page, api());
    await page.goto(PAGE);
    await page.getByRole("button", { name: /Who is Lena B\./ }).click();
    await page.getByRole("option", { name: /Lena Brandt/ }).click();
    await page.getByRole("button", { name: "This is Lena" }).click();
    await expect(page.getByText("Releasing at the next check")).toBeVisible();
    await page.clock.runFor("01:05");
    await expect(
      page.getByText(/^Not released yet: the next check didn't pick it up/),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: /Who is Lena B\./ })).toBeVisible();
    await noAxeViolations(page);
  });
});

test.describe("Jira intake roles and layout", () => {
  test("an editor sees the lists with no controls at all, 0 axe violations", async ({ page }) => {
    await mockApi(
      page,
      api({
        connections: [AS_EDITOR(ON)],
        held: HELD.map((h) => ({ ...h, reporter_account: null })),
        status: { user: "lena.brandt", role: "editor" },
      }),
    );
    await page.goto(PAGE);
    await expect(page.getByText(/An admin says who each reporter is/)).toBeVisible();
    await expect(
      page.getByRole("button", { name: /This is|Edit filter|Disconnect|Check filter/ }),
    ).toHaveCount(0);
    await noAxeViolations(page);
  });

  for (const state of ["held", "picker", "edit"] as const) {
    test(`long summaries and long JQL don't overflow at 390 (${state})`, async ({ page }) => {
      await page.setViewportSize({ width: 390, height: 844 });
      const long = {
        ...ON,
        scope: { ...ON.scope, intake: { filter: LONG_JQL } },
      };
      await mockApi(page, api({ connections: [long], held: LONG_HELD }));
      await page.goto(PAGE);
      await expect(page.getByText("Waiting for an owner")).toBeVisible();
      if (state === "picker") {
        await page
          .getByRole("button", { name: /Who is Bartholomew/ })
          .first()
          .click();
        await expect(page.getByRole("dialog")).toBeVisible();
      }
      if (state === "edit") {
        await page.getByRole("button", { name: "Edit filter" }).click();
        await expect(page.getByRole("textbox", { name: "Filter (JQL)" })).toHaveValue(LONG_JQL);
      }
      expect(await overflows(page), `overflow in ${state}`).toBe(false);
      await noAxeViolations(page);
    });
  }
});
