// Finding a request, against mocked API routes
// (PRD 12 §9; e2e/fixtures/request-list.ts searches, filters, counts and pages as list_crs does): the
// URL round trip (a state loaded from a link, a tab change pushed, Back restoring it), the Needs you
// toggle and its count, Waiting on's chip and its remove, Show more's focus on the first new row and
// its count, and a search with no match here jumping to the tab that has it, keeping the search. Each
// state at 1440, 880 and 390: 0 axe violations, nothing scrolls sideways, and nothing in the toolbar
// moves when the toggle turns on. SHOTS_DIR saves each state.
import { expect, test, type Page } from "@playwright/test";
import { anaplanTest, FINANCE, many, serveRequestList } from "./fixtures/request-list";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });
// The rows' relative times are fixed against the fixture's clock (26 Nov 2026, 10:30 UTC).
test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-11-26T10:30:00Z"));
});

const search = (page: Page) => page.getByRole("searchbox", { name: "Search requests" });
const toggle = (page: Page) => page.getByRole("checkbox", { name: "Needs you" });
/** The list's status line: the strip's polite region. */
const status = (page: Page) => page.locator("section [role=status]").first();
const rows = (page: Page) => page.locator("[data-cr]");

const shot = async (page: Page, name: string) => {
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/${name}.png`, fullPage: true });
};

async function noOverflow(page: Page) {
  const overflows = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflows, "nothing scrolls sideways").toBe(false);
}

test("the URL holds the state: a link loads it, a tab change pushes, Back restores it", async ({
  page,
}) => {
  const asked = await serveRequestList(page, anaplanTest());
  await page.goto("/requests/?q=safety&needs_you=1&sort=risk");
  await expect(search(page)).toHaveValue("safety");
  await expect(toggle(page)).toBeChecked();
  await expect(page.getByRole("button", { name: "Sort: Highest risk" })).toBeVisible();
  await expect(status(page)).toHaveText(/^\d+ of 18 match “safety” and need you$/);
  const sent = asked.find((p) => p.get("limit") === "25");
  expect(sent?.get("q")).toBe("safety");
  expect(sent?.get("needs_you")).toBe("true");
  expect(sent?.get("sort")).toBe("risk");
  // The search and sort carry to another tab; the toggle belongs to its tab.
  await page.getByRole("tab", { name: /^Completed/ }).click();
  await expect(page).toHaveURL(/\/requests\/\?list=completed&q=safety&sort=risk$/);
  await page.goBack();
  await expect(page).toHaveURL(/\/requests\/\?q=safety&needs_you=1&sort=risk$/);
  await expect(toggle(page)).toBeChecked();
  await expect(page.getByRole("tab", { name: /^My requests/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
});

test("Needs you counts the tab's requests that need you, and keeps only those", async ({
  page,
}) => {
  await serveRequestList(page, anaplanTest());
  await page.goto("/requests/");
  await expect(rows(page)).toHaveCount(18);
  await expect(toggle(page)).toHaveAccessibleDescription("9");
  const before = await page
    .getByRole("search")
    .evaluate((bar) =>
      Array.from(bar.children).map((c) => Math.round(c.getBoundingClientRect().left)),
    );
  await toggle(page).click();
  await expect(toggle(page)).toBeChecked();
  await expect(page).toHaveURL(/\?needs_you=1$/);
  await expect(rows(page)).toHaveCount(9);
  await expect(status(page)).toHaveText("9 of 18 need you");
  // Nothing in the toolbar moves when it turns on.
  const after = await page
    .getByRole("search")
    .evaluate((bar) =>
      Array.from(bar.children).map((c) => Math.round(c.getBoundingClientRect().left)),
    );
  expect(after).toEqual(before);
  for (const r of await rows(page).all())
    await expect(r.locator("> p").first()).toContainText(/^Needs you/);
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page).toHaveURL(/\/requests\/$/);
  await expect(rows(page)).toHaveCount(18);
});

test("Waiting on becomes the chip, and its remove clears it and returns focus", async ({
  page,
}) => {
  await serveRequestList(page, anaplanTest());
  await page.goto("/requests/");
  await page.getByRole("button", { name: "Waiting on: Anyone" }).click();
  await page.getByRole("option", { name: /finance/ }).click();
  await expect(page).toHaveURL(new RegExp(`\\?waiting=${FINANCE}$`));
  const chip = page.getByRole("button", { name: "Waiting on: finance" });
  await expect(chip).toBeVisible();
  await expect(status(page)).toHaveText(/^\d+ of 18 waiting on finance$/);
  await page.getByRole("button", { name: "Remove the Waiting on filter" }).click();
  await expect(page.getByRole("button", { name: "Waiting on: Anyone" })).toBeFocused();
  await expect(page).toHaveURL(/\/requests\/$/);
});

test("Show more adds the next 25, focus on the first new row, and says how many show", async ({
  page,
}) => {
  const asked = await serveRequestList(page, many(30));
  await page.goto("/requests/");
  await expect(rows(page)).toHaveCount(25);
  await expect(page.getByText("Showing 25 of 30")).toBeVisible();
  await page.getByRole("button", { name: "Show more" }).click();
  await expect(rows(page)).toHaveCount(30);
  await expect(page.getByRole("link", { name: /^Synthetic request 26:/ })).toBeFocused();
  await expect(page.getByText("Showing 30 of 30")).toBeVisible();
  await expect(page.getByRole("button", { name: "Show more" })).toHaveCount(0);
  expect(asked.filter((p) => p.get("limit") === "25").map((p) => p.get("offset"))).toEqual([
    "0",
    "25",
  ]);
});

test("a search with no match here points to the tab that has it, keeping the search", async ({
  page,
}) => {
  await serveRequestList(page, anaplanTest());
  await page.goto("/requests/");
  await search(page).fill("1048");
  await expect(page.getByRole("heading", { name: "No matches in My requests" })).toBeVisible();
  await expect(page.getByText("“1048” matches 1 in Completed.")).toBeVisible();
  await expect(page.getByRole("tab", { name: "Completed, 1" })).toBeVisible();
  await page.getByRole("button", { name: "Show it in Completed" }).click();
  await expect(page).toHaveURL(/\?list=completed&q=1048$/);
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first().locator("mark")).toHaveText(["CR-1048", "CR-1048"]);
});

/** Each state, as a step from the default page. */
const STATES: { name: string; url: string; act?: (page: Page) => Promise<void>; ready: RegExp }[] =
  [
    { name: "default", url: "/requests/", ready: /^18 requests$/ },
    { name: "needs-you", url: "/requests/?needs_you=1", ready: /^9 of 18 need you/ },
    { name: "waiting-on", url: `/requests/?waiting=${FINANCE}`, ready: /waiting on finance/ },
    { name: "search-words", url: "/requests/?q=quota", ready: /match “quota”/ },
    { name: "sort-newest", url: "/requests/?sort=created", ready: /^18 requests$/ },
    { name: "elsewhere", url: "/requests/?q=1048", ready: /^0 of 18 match/ },
    { name: "nothing", url: "/requests/?q=payroll+tax", ready: /^0 of 18 match/ },
    { name: "completed", url: "/requests/?list=completed", ready: /^5 requests$/ },
    {
      name: "none-need-you",
      url: "/requests/?needs_you=1&q=cash",
      ready: /^0 of 18 match “cash” and need you/,
    },
    {
      name: "filter-hides-all",
      url: "/requests/",
      ready: /^18 requests$/,
      act: async (page) => {
        await page.getByRole("button", { name: "Waiting on: Anyone" }).click();
        await page.getByRole("option", { name: /finance/ }).click();
        await expect(page.getByRole("button", { name: "Waiting on: finance" })).toBeVisible();
        await toggle(page).click();
        await expect(toggle(page)).toBeChecked();
        await expect(page.getByRole("heading", { name: "None waiting on finance" })).toBeVisible();
      },
    },
    {
      name: "waiting-open",
      url: "/requests/",
      ready: /^18 requests$/,
      act: async (page) => {
        await page.getByRole("button", { name: "Waiting on: Anyone" }).click();
        await expect(page.getByRole("listbox", { name: "Waiting on" })).toBeVisible();
      },
    },
  ];

for (const width of [1440, 880, 390])
  for (const state of STATES)
    test(`${state.name} at ${String(width)}: 0 axe violations, no sideways scroll`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await serveRequestList(page, anaplanTest());
      await page.goto(state.url);
      await expect(status(page)).toHaveText(state.ready);
      if (state.act) await state.act(page);
      await noAxeViolations(page);
      await noOverflow(page);
      await shot(page, `${state.name}-${String(width)}`);
    });

for (const width of [1440, 880, 390]) {
  test(`loading, then the error at ${String(width)}: the toolbar stays`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    let hold = true;
    let fail = true;
    await serveRequestList(page, anaplanTest(), { hold: () => hold, fail: () => fail });
    await page.goto("/requests/");
    await expect(page.getByText("Loading requests")).toBeVisible();
    await expect(search(page)).toBeEditable();
    await noAxeViolations(page);
    await shot(page, `loading-${String(width)}`);
    hold = false;
    await page.reload();
    await expect(page.getByText("Requests didn't load")).toBeVisible();
    await expect(search(page)).toBeVisible();
    await noAxeViolations(page);
    await shot(page, `error-${String(width)}`);
    fail = false;
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(rows(page)).toHaveCount(18);
  });
}
