// Home's suggestions (ADR 0009 §7),
// against mocked API routes typed from the contract (PRD 12 §9). Every state is checked with axe at 0
// violations at 1440, 880 and 390, and for overflow on the phone; then the flows: choosing a row fills the
// box and nothing is posted until Enter, which carries from_suggestion; a refresh answering 409 shows
// busy, never an error; with more than 3, Show more adds 10 at a time on the rows' text edge. SHOTS_DIR
// saves a full-page screenshot of every state.
import { expect, test, type Page } from "@playwright/test";
import { manySuggestions, stored } from "../test/cr-suggest-api";
import type { Api } from "./fixtures/app-screens";
import { crWorld, mockRequests, type CrWorld } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const FIRST_ROW = /^Suggestion: Make Comm % follow/;
const SECOND_ROW = /^Suggestion: Net only the customer credits/;
const FAILED_AT = "2026-11-14T16:40:00Z";
const EMPTY = { generated_at: null, items: [] };

interface Shot {
  name: string;
  world: Partial<CrWorld>;
  /** The rest of the API's world (no connections, say). */
  api?: Api;
  ready: string | RegExp;
  act?: (page: Page) => Promise<void>;
}

const SHOTS: Shot[] = [
  { name: "recent", world: { suggestions: stored() }, ready: "Suggested by" },
  {
    name: "viewer",
    world: { suggestions: stored(), user: "marcus.delaney" },
    ready: "Suggested by",
  },
  {
    name: "refreshing",
    world: { suggestions: stored({ state: "preparing" }) },
    ready: "Refreshing…",
  },
  {
    name: "recent-failed",
    world: { suggestions: stored({ state: "failed", failed_at: FAILED_AT }) },
    ready: "didn't finish, so these are still the ones from 16:21",
  },
  {
    name: "recent-empty",
    world: { suggestions: stored(EMPTY) },
    ready: "No suggestions yet.",
  },
  {
    name: "recent-empty-preparing",
    world: { suggestions: stored({ state: "preparing", ...EMPTY }) },
    ready: "Refreshing…",
  },
  {
    name: "recent-empty-failed",
    world: { suggestions: stored({ state: "failed", failed_at: FAILED_AT, ...EMPTY }) },
    ready: "couldn't be prepared this time. You can try again.",
  },
  {
    name: "prefilled",
    world: { suggestions: stored() },
    ready: "Suggested by",
    act: async (page) => {
      await page.getByRole("button", { name: FIRST_ROW }).click();
      await expect(page.getByText("Filled in from a suggestion.")).toBeVisible();
    },
  },
  {
    name: "dismissed",
    world: { suggestions: stored() },
    ready: "Suggested by",
    act: async (page) => {
      await page.getByRole("button", { name: "Dismiss suggestion" }).nth(1).click();
      await expect(page.getByRole("button", { name: "Undo" })).toBeFocused();
    },
  },
  {
    // 5 stored: the first 3, then Show more draws the other 2 and goes.
    name: "more",
    world: { suggestions: stored() },
    ready: "Suggested by",
    act: async (page) => {
      await page.getByRole("button", { name: "Show more" }).click();
      await expect(
        page.getByRole("button", { name: /^Suggestion: Add an accelerator/ }),
      ).toBeVisible();
    },
  },
  {
    name: "expanded",
    world: { suggestions: stored() },
    ready: "Suggested by",
    act: async (page) => {
      await page.getByRole("button", { name: "+2 more it touches" }).click();
      await expect(page.getByRole("button", { name: "Show fewer" })).toBeVisible();
    },
  },
  {
    name: "first",
    world: { stage: "none", suggestions: stored() },
    ready: "No requests yet. Start from a suggestion:",
  },
  {
    // Never general examples: an admin gets the section to prepare some.
    name: "first-nothing-synced",
    world: { stage: "none" },
    ready: "No suggestions yet. Refresh to prepare some from your connected systems.",
  },
  {
    // No system connected: the composer is disabled and says why.
    name: "first-no-connection",
    world: { stage: "none" },
    api: { connections: [] },
    ready: "Connect a system so LOGIQ has something to read.",
  },
  {
    name: "first-preparing",
    world: { stage: "none", suggestions: stored({ state: "preparing", ...EMPTY }) },
    ready: "Preparing suggestions from your data…",
  },
  {
    name: "first-failed",
    world: {
      stage: "none",
      suggestions: stored({ state: "failed", failed_at: FAILED_AT, ...EMPTY }),
    },
    ready: "couldn't be prepared this time",
  },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`home ${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await page.emulateMedia({ reducedMotion: "reduce" });
      await mockRequests(page, crWorld(shot.world), shot.api);
      await page.goto("/");
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.act) await shot.act(page);
      await noAxeViolations(page);
      if (size.width < 400) {
        const overflows = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(overflows, `Home overflows horizontally at ${size.label}`).toBe(false);
      }
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

test("choosing a suggestion fills the box; nothing is posted until Enter, which carries from_suggestion", async ({
  page,
}) => {
  const world = crWorld({ suggestions: stored() });
  await mockRequests(page, world);
  const posted: unknown[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && new URL(request.url()).pathname.endsWith("/crs"))
      posted.push(request.postDataJSON());
  });
  await page.goto("/");
  await page.getByRole("button", { name: SECOND_ROW }).click();
  const box = page.getByRole("textbox", { name: "Describe a change in Commission FY27" });
  await expect(box).toBeFocused();
  await expect(box).toHaveValue(/^Net only the customer credits/);
  await expect(
    page.getByRole("status").filter({ hasText: "Filled in from a suggestion." }),
  ).toBeVisible();
  expect(posted).toEqual([]);
  await box.press("End");
  await box.pressSequentially(" Credits only.");
  await box.press("Enter");
  await expect(page).toHaveURL(/\/requests\/\?cr=CR-1042&tab=foryou/);
  expect(posted).toEqual([
    {
      text: "Net only the customer credits raised in the same payout period out of the commission basis. Credits only.",
      from_suggestion: "5e1a0001-0000-4000-8000-000000000002",
      auto_route_departments: [],
      auto_route_people: [],
    },
  ]);
});

test("a refresh answering 409 shows busy, not an error", async ({ page }) => {
  await mockRequests(page, crWorld({ suggestions: stored(), refreshStatus: 409 }));
  await page.goto("/");
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect(page.getByRole("button", { name: "Refreshing…" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  // The note on screen (its words are also announced in the live region).
  await expect(
    page.locator("p:not([role=status])", { hasText: "These stay until the new ones are ready." }),
  ).toBeVisible();
  await expect(page.getByText(/didn't start/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: FIRST_ROW })).toBeVisible();
});

test("an editor with requests and none stored prepares some: busy, then the list arrives", async ({
  page,
}) => {
  const world = crWorld({ suggestions: stored(EMPTY) });
  await mockRequests(page, world);
  await page.goto("/");
  await expect(
    page.locator("p:not([role=status])", { hasText: "No suggestions yet." }),
  ).toBeVisible();
  const refresh = page.getByRole("button", { name: "Refresh" });
  await refresh.click();
  await expect(page.getByRole("button", { name: "Refreshing…" })).toBeFocused();
  await expect(
    page.locator("p:not([role=status])", { hasText: "Preparing suggestions from your data…" }),
  ).toBeVisible();
  // The run finishes; the next 5 s poll brings the list, and Refresh keeps its focus.
  world.suggestions = stored();
  await expect(page.getByRole("button", { name: FIRST_ROW })).toBeVisible({ timeout: 10_000 });
  await expect(refresh).toBeFocused();
  await expect(page.getByRole("status").filter({ hasText: "Suggestions updated." })).toBeAttached();
});

/** Where a box's text starts: the footer's label and a row's text share one edge. */
const textLeft = (l: ReturnType<Page["locator"]>) =>
  l.evaluate((el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    return Math.round(range.getBoundingClientRect().left);
  });

for (const size of WIDTHS)
  test(`15 suggestions at ${size.label}: 3, then Show more adds 10 on the rows' text edge, focus and count, axe 0`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await mockRequests(page, crWorld({ suggestions: stored({ items: manySuggestions(15) }) }));
    await page.goto("/");
    const section = page.getByRole("region", { name: "Suggestions" });
    const rows = section.getByRole("listitem");
    await expect(rows).toHaveCount(3);
    const more = section.getByRole("button", { name: "Show more" });
    const firstText = rows.first().getByText(/^Make Comm % follow/);
    expect(await textLeft(more), "Show more starts on the rows' text edge").toBe(
      await textLeft(firstText),
    );
    await noAxeViolations(page);
    const dir = process.env.SHOTS_DIR;
    if (dir) await page.screenshot({ path: `${dir}/many-${size.label}.png`, fullPage: true });
    await more.focus();
    await page.keyboard.press("Enter");
    await expect(rows).toHaveCount(13);
    await expect(
      section.getByRole("button", {
        name: "Suggestion: Calculate sales partner commission on the order amount net of returns.",
      }),
    ).toBeFocused();
    await expect(section.getByRole("status")).toHaveText("Showing 13 of 15");
    await noAxeViolations(page);
    if (dir) await page.screenshot({ path: `${dir}/many-more-${size.label}.png`, fullPage: true });
    await more.click();
    await expect(rows).toHaveCount(15);
    await expect(section.getByRole("status")).toHaveText("Showing 15 of 15");
    await expect(more).toHaveCount(0);
    if (size.width < 400) {
      const overflows = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(overflows, `Home overflows horizontally at ${size.label}`).toBe(false);
    }
    await noAxeViolations(page);
  });
