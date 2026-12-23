// The Knowledge base (ADR 0017 §9, the approved knowledge-base design):
// every view and state with axe at 0 at 1440, 880 and 390 and no sideways scroll on the phone;
// then an admin's tour (menu → Sources → a kind → Browse search → an entry → a neighbour → Show all →
// Decisions with the project filter → a decision → Retire with its error, then success), a non-admin
// with no menu entry and the 403 card, Purge confirmed in place, and the Sources rows' shared edges.
// The API is served from synthetic fixtures (PRD 12 §9). SHOTS_DIR saves a screenshot of every state.
import { expect, test, type Page } from "@playwright/test";
import { mockApi } from "./fixtures/app-screens";
import { mockKb, type KbWorld } from "./fixtures/knowledge";
import { noAxeViolations, runShots, type Shot } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const VIEWER = { status: { user: "ola.nwosu", role: "viewer" as const } };
const kb =
  (world: KbWorld = {}) =>
  (page: Page) =>
    mockKb(page, world);

/** Wait until a dialog's or popover's entrance has finished, so axe reads its real colours. */
async function settled(page: Page) {
  await page.waitForFunction(() =>
    document
      .getAnimations()
      .every(
        (a) =>
          a.playState !== "running" ||
          !(a.effect as KeyframeEffect | null)?.target?.closest(
            "[role=dialog], [data-slot=modal-backdrop], [data-slot=popover-content]",
          ),
      ),
  );
}

const SHOTS: Shot[] = [
  { name: "kb-sources", url: "/knowledge/", ready: "What's stored", before: kb() },
  {
    name: "kb-loading",
    url: "/knowledge/",
    ready: "Knowledge base",
    before: kb({ hold: true }),
  },
  {
    name: "kb-empty",
    url: "/knowledge/",
    ready: "Nothing is stored yet",
    before: kb({ empty: true }),
  },
  {
    name: "kb-error",
    url: "/knowledge/",
    ready: "The knowledge base didn't load",
    before: kb({ failing: true }),
  },
  {
    name: "kb-browse",
    url: "/knowledge/?tab=browse&q=commission",
    ready: /62 matches/,
    before: kb(),
  },
  {
    name: "kb-kind-filter",
    url: "/knowledge/?tab=browse",
    ready: /62 entries/,
    before: kb(),
    act: async (page) => {
      await page.getByRole("button", { name: /Kind:/ }).click();
      await expect(page.getByRole("option", { name: /All kinds/ })).toBeFocused();
      await settled(page);
    },
  },
  {
    name: "kb-no-match",
    url: "/knowledge/?tab=browse&q=zzzz",
    ready: "Nothing matches “zzzz”",
    before: kb(),
  },
  { name: "kb-entry", url: "/knowledge/?node=13835", ready: "Links to check", before: kb() },
  {
    name: "kb-entry-gone",
    url: "/knowledge/?node=999",
    ready: "This entry is gone since the last sync",
    before: kb(),
  },
  { name: "kb-decisions", url: "/knowledge/?tab=decisions", ready: /43 in force/, before: kb() },
  {
    name: "kb-decisions-project",
    url: "/knowledge/?tab=decisions&proj=1",
    ready: /24 in force decided or reused/,
    before: kb(),
  },
  {
    name: "kb-decisions-retired",
    url: "/knowledge/?tab=decisions&status=retired",
    ready: "No decision is retired.",
    before: kb(),
  },
  {
    name: "kb-decision",
    url: "/knowledge/?decision=D-0142",
    ready: "Retire or supersede",
    before: kb(),
  },
  {
    name: "kb-retire",
    url: "/knowledge/?decision=D-0142",
    ready: "Retire or supersede",
    before: kb(),
    act: async (page) => {
      await page.getByRole("button", { name: "Retire", exact: true }).click();
      await expect(page.getByRole("button", { name: "Keep it" })).toBeFocused();
      await settled(page);
    },
  },
  {
    name: "kb-supersede",
    url: "/knowledge/?decision=D-0142",
    ready: "Retire or supersede",
    before: kb(),
    act: async (page) => {
      await page.getByRole("button", { name: "Supersede", exact: true }).click();
      await expect(page.getByRole("dialog", { name: "Supersede D-0142?" })).toBeVisible();
      await settled(page);
    },
  },
  {
    name: "kb-contracts",
    url: "/knowledge/?tab=contracts",
    ready: "CR-1042 · contract v2",
    before: kb(),
  },
  {
    name: "kb-contract",
    url: "/knowledge/?contract=CR-1042:2",
    ready: "What it covers",
    before: kb(),
  },
  {
    name: "kb-health-code",
    url: "/knowledge/?source=con_github",
    ready: "Index checks",
    before: kb(),
  },
  {
    name: "kb-health-planning",
    url: "/knowledge/?source=con_anaplan",
    ready: "Stale entries",
    before: kb(),
  },
  {
    name: "kb-purge-confirm",
    url: "/knowledge/?source=con_anaplan",
    ready: "Stale entries",
    before: kb(),
    act: async (page) => {
      await page.getByRole("button", { name: "Purge 412 entries" }).click();
      await expect(page.getByRole("button", { name: "Purge 412 entries" })).toBeFocused();
    },
  },
  {
    name: "kb-not-admin",
    url: "/knowledge/",
    api: VIEWER,
    ready: "For admins only",
    before: kb({ forbidden: true }),
  },
];

test.describe("Knowledge base screens", () => {
  runShots(SHOTS);
});

async function open(page: Page, url: string, world: KbWorld = {}) {
  await mockApi(page);
  await mockKb(page, world);
  await page.goto(url);
}

test("an admin's tour: menu, a kind, search, an entry, a neighbour, Show all, decisions and Retire", async ({
  page,
}) => {
  await open(page, "/");
  await page.getByRole("button", { name: /^Account:/ }).click();
  await page.getByRole("menuitem", { name: "Knowledge base" }).click();
  await expect(page.getByRole("heading", { name: "Sources", level: 2 })).toBeVisible();

  await page.getByRole("link", { name: "Functions and symbols" }).click();
  await expect(page).toHaveURL(/tab=browse&kind=symbol/);
  await page.getByRole("searchbox", { name: "Search the index" }).fill("commission");
  await expect(
    page.getByRole("status").filter({ hasText: "62 matches for “commission”" }),
  ).toBeVisible();
  await expect(page).toHaveURL(/q=commission/);
  await page.getByRole("button", { name: "Show more" }).click();
  await expect(page.getByRole("link", { name: "commission_helper_0" })).toBeFocused();

  await page.getByRole("link", { name: "calculate_commission" }).first().click();
  const title = page.getByRole("heading", { level: 1, name: "calculate_commission" });
  await expect(title).toBeFocused();
  await expect(page.getByText("All 4 of its calls were matched by name only.")).toBeVisible();
  const canvas = page.getByRole("group", { name: "Links in and out of calculate_commission" });
  await expect(
    canvas.getByRole("link", { name: /flt called by calculate_commission, matched by name only/ }),
  ).toBeVisible();

  await canvas
    .getByRole("link", { name: /^SellingController contains calculate_commission/ })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "SellingController" })).toBeFocused();
  await expect(page.getByText("No links in or out.")).toBeVisible();

  await page.goto("/knowledge/?tab=browse&linked=13835&edge=calls&dir=in");
  await expect(page.getByText("Calls calculate_commission")).toBeVisible();

  await page.getByRole("tab", { name: /Decisions/ }).click();
  await expect(page.getByRole("status").filter({ hasText: "43 in force across" })).toBeVisible();
  const mine = page.getByRole("checkbox", { name: "This project's requests" });
  await mine.click();
  await expect(mine).toBeChecked();
  await expect(
    page.getByRole("status").filter({ hasText: "24 in force decided or reused" }),
  ).toBeVisible();
  await expect(mine).toBeFocused();
  await expect(page).toHaveURL(/proj=1/);

  await page.getByRole("link", { name: "Customer credits reduce the commission basis" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  await page.getByRole("button", { name: "Retire", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Retire D-0142?" });
  await expect(dialog.getByText("CR-1043 keeps it")).toBeVisible();
  await dialog.getByRole("button", { name: "Retire D-0142" }).click();
  await expect(dialog.getByText("Say why, in a few words.")).toBeVisible();
  await expect(dialog.getByRole("textbox", { name: "Why retire it?" })).toBeFocused();
  await dialog.getByRole("textbox", { name: "Why retire it?" }).fill("409 please");
  await dialog.getByRole("button", { name: "Retire D-0142" }).click();
  await expect(dialog.getByText("Already superseded by D-0177")).toBeVisible();
  await dialog.getByRole("textbox", { name: "Why retire it?" }).fill("Finance changed the policy");
  await dialog.getByRole("button", { name: "Retire D-0142" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByText(/Retired by Sofia Lindqvist/).first()).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "D-0142 retired" })).toBeAttached();
  await expect(page.getByRole("heading", { name: "Retire or supersede" })).toBeHidden();
});

test("a non-admin has no menu entry, and the URL gives the For admins only card", async ({
  page,
}) => {
  await mockApi(page, VIEWER);
  await mockKb(page, { forbidden: true });
  await page.goto("/");
  await page.getByRole("button", { name: /^Account:/ }).click();
  await expect(page.getByRole("menuitem", { name: "Sign out" })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: "Knowledge base" })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page.goto("/knowledge/?tab=browse");
  await expect(page.getByText("For admins only")).toBeVisible();
  await expect(page.getByText("calculate_commission")).toHaveCount(0);
});

test("Purge confirms in place; Keep them returns focus, and Purge says what went", async ({
  page,
}) => {
  await open(page, "/knowledge/?source=con_anaplan");
  const purge = page.getByRole("button", { name: "Purge 412 entries" });
  await purge.click();
  const confirm = page.getByRole("group", { name: /Purge m_q3's 412 entries\?/ });
  await expect(confirm.getByRole("button", { name: "Purge 412 entries" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(purge).toBeFocused();
  await purge.click();
  await confirm.getByRole("button", { name: "Purge 412 entries" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Purged 412 entries from m_q3 just now" }),
  ).toBeAttached();
  await expect(page.getByRole("heading", { name: "Stale entries" })).toBeHidden();
  await noAxeViolations(page);
});

test("Sync now queues every model and says the page follows them", async ({ page }) => {
  await open(page, "/knowledge/?source=con_anaplan");
  await page.getByRole("button", { name: "Sync now" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Queued: 2 models sync in turn" }),
  ).toBeVisible();
});

for (const width of [1440, 880, 390]) {
  test(`the Sources rows share their edges at ${String(width)}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await open(page, "/knowledge/");
    const rows = page.getByRole("region", { name: "Sources" }).getByRole("listitem");
    await expect(rows).toHaveCount(2);
    const edges = await rows.evaluateAll((items) =>
      items.map((li) => {
        const grid = li.firstElementChild;
        const cells = grid ? [...grid.children] : [];
        // The icon and name by their left edge; the entries and status, right-aligned, by their right.
        return cells.slice(0, 4).map((c, i) => {
          const box = c.getBoundingClientRect();
          return Math.round(i < 2 ? box.left : box.right);
        });
      }),
    );
    expect(edges[1]).toEqual(edges[0]);
  });
}

for (const [width, shown] of [
  [1440, true],
  [390, false],
] as const) {
  test(`the kind table ${shown ? "shows" : "hides"} From in a ${shown ? "wide" : "narrow"} card at ${String(width)}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await open(page, "/knowledge/");
    const table = page.getByRole("table", { name: "Entries by kind" });
    await expect(table.getByRole("columnheader", { name: "Kind" })).toBeVisible();
    const from = table.getByRole("columnheader", { name: "From" });
    if (shown) await expect(from).toBeVisible();
    else await expect(from).toBeHidden();
  });
}
