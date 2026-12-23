// QA for Requests' list, against mocked API routes
// (PRD 12 §9, e2e/fixtures/request-list.ts): two filters changed in quick succession keep both in the
// URL; a search still pausing keeps a toggle set meanwhile; Back and Forward; a shared link reopens
// the same view and bad values fall back; keyboard only (`/`, Esc, the tab order, Show more's focus);
// no layout shift from loading to loaded; Show more's rows stay unique when a request arrives between
// pages; and the states the first spec doesn't reach, each at 1440, 880 and 390 with axe.
import { expect, test, type Page } from "@playwright/test";
import { summary } from "../test/cr-list";
import { stageAt } from "../test/stage";
import { anaplanTest, FINANCE, many, serveRequestList, type Listed } from "./fixtures/request-list";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });
test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-11-26T10:30:00Z"));
});

const search = (page: Page) => page.getByRole("searchbox", { name: "Search requests" });
const toggle = (page: Page) => page.getByRole("checkbox", { name: "Needs you" });
const status = (page: Page) => page.locator("section [role=status]").first();
const rows = (page: Page) => page.locator("[data-cr]");

// The fast-click race (fixed 26 Nov): two changes before the URL re-renders both stay, each landing
// on the latest state asked for (RequestsIndex's `go`).
test("two filters in quick succession both stay in the URL (toggle, then Sort)", async ({
  page,
}) => {
  await serveRequestList(page, anaplanTest());
  await page.goto("/requests/");
  await expect(rows(page)).toHaveCount(18);
  // No wait for the URL between them: as fast as a person double-acting.
  await toggle(page).click();
  await page.getByRole("button", { name: /^Sort: / }).click();
  await page.getByRole("option", { name: "Highest risk" }).click();
  await expect(page).toHaveURL(/[?&]sort=risk/);
  await expect(page).toHaveURL(/[?&]needs_you=1/);
  await expect(toggle(page)).toBeChecked();
});

// The fast-click race (fixed 26 Nov): two changes before the URL re-renders both stay, each landing
// on the latest state asked for (RequestsIndex's `go`).
test("two filters in the same moment both stay in the URL (toggle, then Waiting on)", async ({
  page,
}) => {
  await serveRequestList(page, anaplanTest());
  await page.goto("/requests/");
  await expect(rows(page)).toHaveCount(18);
  await page.getByRole("button", { name: "Waiting on: Anyone" }).click();
  await expect(page.getByRole("option", { name: /finance/ })).toBeVisible();
  // Both clicks in one task: the second handler runs before the first navigation lands.
  await page.evaluate(() => {
    const box = document.querySelector<HTMLInputElement>('input[type="checkbox"]');
    const option = Array.from(document.querySelectorAll<HTMLElement>('[role="option"]')).find((o) =>
      o.textContent.includes("finance"),
    );
    box?.click();
    option?.click();
  });
  await expect(page).toHaveURL(new RegExp(`waiting=${FINANCE}`));
  await expect(page).toHaveURL(/[?&]needs_you=1/);
});

// The fast-click race (fixed 26 Nov): two changes before the URL re-renders both stay, each landing
// on the latest state asked for (RequestsIndex's `go`).
test("a toggle set while the search is still pausing keeps both", async ({ page }) => {
  await serveRequestList(page, anaplanTest());
  await page.goto("/requests/");
  await expect(rows(page)).toHaveCount(18);
  await search(page).fill("safety");
  await toggle(page).click(); // inside the 300 ms pause
  await expect(page).toHaveURL(/[?&]q=safety/);
  await expect(page).toHaveURL(/[?&]needs_you=1/);
  await expect(search(page)).toHaveValue("safety");
});

test("Back and Forward walk the tabs, and a shared link reopens the same view", async ({
  page,
  context,
}) => {
  await serveRequestList(page, anaplanTest());
  await page.goto("/requests/?q=safety&sort=created");
  await expect(search(page)).toHaveValue("safety");
  await page.getByRole("tab", { name: /^Completed/ }).click();
  await expect(page).toHaveURL(/\?list=completed&q=safety&sort=created$/);
  await page.goBack();
  await expect(page).toHaveURL(/\?q=safety&sort=created$/);
  await expect(page.getByRole("tab", { name: /^My requests/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.goForward();
  await expect(page).toHaveURL(/\?list=completed&q=safety&sort=created$/);
  await expect(page.getByRole("tab", { name: /^Completed/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(search(page)).toHaveValue("safety");
  await expect(page.getByRole("button", { name: "Sort: Newest" })).toBeVisible();
  // The same link in a new tab: the same view.
  const shared = await context.newPage();
  await serveRequestList(shared, anaplanTest());
  await shared.goto(`/requests/?waiting=${FINANCE}&sort=risk`);
  await expect(shared.getByRole("button", { name: "Waiting on: finance" })).toBeVisible();
  await expect(shared.getByRole("button", { name: "Sort: Highest risk" })).toBeVisible();
  await shared.close();
});

test("unknown values in a link fall back to the defaults", async ({ page }) => {
  const asked = await serveRequestList(page, anaplanTest());
  await page.goto("/requests/?list=everything&sort=newest&needs_you=yes&waiting=finance&by=ada");
  await expect(rows(page)).toHaveCount(18);
  await expect(page.getByRole("tab", { name: /^My requests/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(toggle(page)).not.toBeChecked();
  await expect(page.getByRole("button", { name: "Waiting on: Anyone" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Sort: Last update" })).toBeVisible();
  const sent = asked.find((p) => p.get("limit") === "25");
  expect([...(sent?.keys() ?? [])].sort()).toEqual(["limit", "offset", "scope", "sort"]);
});

test("keyboard only: / focuses the search, Esc clears it, and the tab order", async ({ page }) => {
  await serveRequestList(page, anaplanTest());
  await page.goto("/requests/?q=safety");
  await expect(search(page)).toHaveValue("safety");
  await page.locator("body").click({ position: { x: 5, y: 5 } });
  await page.keyboard.press("/");
  await expect(search(page)).toBeFocused();
  await expect(search(page)).toHaveValue("safety"); // the slash isn't typed
  await page.keyboard.press("Escape");
  await expect(search(page)).toHaveValue("");
  await expect(page).toHaveURL(/\/requests\/$/);
  // From the selected tab: the search, Needs you, Waiting on, Sort, then the first row.
  await page.getByRole("tab", { name: /^My requests/ }).focus();
  const order: string[] = [];
  for (let i = 0; i < 5; i++) {
    await page.keyboard.press("Tab");
    order.push(
      await page
        .locator(":focus")
        .evaluate((el: HTMLInputElement) =>
          [
            el.tagName.toLowerCase(),
            el.type,
            (el.getAttribute("aria-label") ?? el.labels?.[0]?.textContent ?? el.textContent)
              .trim()
              .slice(0, 30),
          ].join(":"),
        ),
    );
  }
  expect(order, order.join(" | ")).toEqual([
    expect.stringMatching(/^input:search:/),
    expect.stringMatching(/^input:checkbox:Needs you/),
    expect.stringMatching(/Waiting on/),
    expect.stringMatching(/Sort/),
    expect.stringMatching(/^a:/),
  ]);
  // Space toggles the checkbox; Sort opens on Enter with the chosen option focused.
  await toggle(page).focus();
  await page.keyboard.press("Space");
  await expect(page).toHaveURL(/\?needs_you=1$/);
  await page.getByRole("button", { name: /^Sort: / }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("option", { name: "Last update" })).toBeFocused();
  await page.keyboard.press("End");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/sort=risk/);
  await expect(page.getByRole("button", { name: "Sort: Highest risk" })).toBeFocused();
});

test("Show more by keyboard: focus moves to the first new row", async ({ page }) => {
  await serveRequestList(page, many(30));
  await page.goto("/requests/");
  await expect(rows(page)).toHaveCount(25);
  await page.getByRole("button", { name: "Show more" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("link", { name: /^Synthetic request 26:/ })).toBeFocused();
});

// Tab widths hold (fixed 26 Nov): the counts' skeleton is the counts' own 2ch of tabular figures
// (design §8.4).
test("no layout shift from loading to loaded", async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as { __cls: number };
    w.__cls = 0;
    new PerformanceObserver((list) => {
      for (const e of list.getEntries() as (PerformanceEntry & {
        value: number;
        hadRecentInput: boolean;
      })[])
        if (!e.hadRecentInput) w.__cls += e.value;
    }).observe({ type: "layout-shift", buffered: true });
  });
  let release: () => void = () => undefined;
  const gate = new Promise<void>((r) => (release = r));
  await serveRequestList(page, anaplanTest());
  await page.route(/\/api\/projects\/[^/]+\/crs\?/, async (route) => {
    await gate;
    await route.fallback();
  });
  await page.goto("/requests/");
  await expect(page.getByText("Loading requests")).toBeVisible();
  const where = () =>
    page.evaluate(() => {
      const bar = document.querySelector('[role="search"]');
      const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
      const card = document.querySelector("section");
      return {
        bar: Array.from(bar?.children ?? []).map((c) => {
          const r = c.getBoundingClientRect();
          return [Math.round(r.left), Math.round(r.top)];
        }),
        tabs: tabs.map((t) => Math.round(t.getBoundingClientRect().width)),
        card: Math.round(card?.getBoundingClientRect().top ?? -1),
      };
    });
  const loading = await where();
  release();
  await expect(rows(page)).toHaveCount(18);
  const loaded = await where();
  expect(loaded.bar, "the toolbar holds still").toEqual(loading.bar);
  expect(loaded.card, "the list card's top holds").toEqual(loading.card);
  const cls = await page.evaluate(() => (window as unknown as { __cls: number }).__cls);
  expect.soft(cls, "cumulative layout shift").toBeLessThan(0.01);
  expect(loaded.tabs, "the tabs keep their widths as the counts arrive").toEqual(loading.tabs);
});

// Fixed 26 Nov: offset paging repeats a row a new request pushed down a page; useCrList keeps the
// first.
test("Show more keeps each row once when a request arrives between pages", async ({ page }) => {
  const all = many(30);
  await serveRequestList(page, all);
  await page.goto("/requests/");
  await expect(rows(page)).toHaveCount(25);
  all.unshift({
    tab: "mine",
    text: "",
    row: summary({
      id: "CR-1200",
      title: "Arrived while paging",
      stage: stageAt({ step: "understand", state: "waiting", label: "Waiting" }),
      updated_at: "2026-11-26T10:29:00Z",
    }),
  } satisfies Listed);
  await page.getByRole("button", { name: "Show more" }).click();
  await expect(page.getByText(/^Showing \d+ of 31$/)).toBeVisible();
  const ids = await rows(page).evaluateAll((els) => els.map((e) => e.getAttribute("data-cr")));
  expect(new Set(ids).size, `rows: ${ids.join(", ")}`).toBe(ids.length);
});

/** Involved with two requesters, so Raised by shows; Archived with two. */
function involvedWorld(): Listed[] {
  const people = [
    { id: "0a1b2c3d-0000-4000-8000-000000000001", display_name: "Ada Okafor" },
    { id: "0a1b2c3d-0000-4000-8000-000000000002", display_name: "Lena Novak" },
  ];
  return [0, 1, 2, 3].map((i) => ({
    tab: i < 2 ? "involved" : "archived",
    text: "Pay the accelerator on the credit after payout.",
    row: summary({
      id: `CR-${String(1090 + i)}`,
      title: `Theirs ${String(i + 1)}: split deal at exactly 100% of quota`,
      raised_by: people[i % 2],
      stage: stageAt({ step: "understand", state: "waiting", label: "Waiting on answers" }),
      updated_at: `2026-11-2${String(5 - (i % 3))}T09:00:00Z`,
    }),
  }));
}

const MORE_STATES: { name: string; url: string; world: () => Listed[]; ready: RegExp }[] = [
  {
    name: "involved",
    url: "/requests/?list=involved",
    world: involvedWorld,
    ready: /^2 requests$/,
  },
  {
    name: "archived",
    url: "/requests/?list=archived",
    world: involvedWorld,
    ready: /^2 requests$/,
  },
  { name: "paged", url: "/requests/", world: () => many(30), ready: /^30 requests$/ },
  { name: "empty-tab", url: "/requests/?list=involved", world: anaplanTest, ready: /./ },
];

for (const width of [1440, 880, 390])
  for (const state of MORE_STATES)
    test(`${state.name} at ${String(width)}: 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await serveRequestList(page, state.world());
      await page.goto(state.url);
      if (state.name === "empty-tab")
        await expect(page.getByRole("tab", { name: "Involved, 0" })).toBeVisible();
      else await expect(status(page)).toHaveText(state.ready);
      await noAxeViolations(page);
      const overflows = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(overflows, "nothing scrolls sideways").toBe(false);
    });

test("control: the same two filters with the URL awaited between them", async ({ page }) => {
  await serveRequestList(page, anaplanTest());
  await page.goto("/requests/");
  await expect(rows(page)).toHaveCount(18);
  await toggle(page).click();
  await expect(page).toHaveURL(/[?&]needs_you=1/);
  await page.getByRole("button", { name: /^Sort: / }).click();
  await page.getByRole("option", { name: "Highest risk" }).click();
  await expect(page).toHaveURL(/\?needs_you=1&sort=risk$/);
});

// Fixed 26 Nov: the names come from the tab read with no filter (useCrList's `useBase`), so a link
// whose filter holds no row still names it.
test("a shared link whose filter hides every row still names it", async ({ page }) => {
  await serveRequestList(page, anaplanTest());
  // Needs you rows never wait on finance in this world, so the link's filter holds none.
  await page.goto(`/requests/?needs_you=1&waiting=${FINANCE}`);
  await expect(toggle(page)).toBeChecked();
  await expect(page.getByRole("button", { name: "Waiting on: finance" })).toBeVisible();
});
