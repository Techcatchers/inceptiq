// Follow-up notices (ADR 0015 §13),
// against mocked API routes typed from the schema (PRD 12 §9): the parent's requester and a signer
// who wasn't brought in, on For you and in the bell. Every state with axe at 0 at 1440, 880 and 390,
// no overflow on the phone; SHOTS_DIR saves a full-page screenshot of each. Then the flows: Dismiss
// and Undo from both places (their routes and bodies), the dot only with nothing waiting and gone
// once the bell opens, the bell's times on one x, and a bell row landing on its card.
import { expect, test, type Page } from "@playwright/test";
import {
  ARCHIVED_FOLLOW_UP,
  OPEN_FOLLOW_UP,
  PREFILL,
  REPLACED_PART,
  REPLACED_WHOLE,
  SIGNED_STAGE,
  WITHDRAWN_FOLLOW_UP,
} from "../test/change-this";
import type { S } from "../test/fixtures";
import {
  ARCHIVED,
  FOR_REQUESTER,
  MEI,
  noticeItem,
  replaced,
  started,
  WHOLE,
} from "../test/notices";
import { mockLineage, type Lineage } from "./fixtures/change-this";
import { MIXED_INBOX, mockNotices } from "./fixtures/notices";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const PAGE = "/requests/?cr=CR-1042";
const PARENT = (over: Lineage["cr"] = {}): Lineage["cr"] => ({ stage: SIGNED_STAGE, ...over });
const CAN_CHANGE = (over: Lineage["cr"] = {}) =>
  PARENT({ can_change: true, change_prefill: PREFILL, ...over });
const BY_MEI = { ...OPEN_FOLLOW_UP, requester: MEI };
const LENA = { user: "lena.brandt", actingAs: "Sales Operations" };
const BELL = /^Updates in /;

interface Shot {
  name: string;
  lineage: Lineage;
  notices?: S["NoticeItem"][];
  inbox?: S["InboxItem"][];
  ready: string | RegExp;
  act?: (page: Page) => Promise<void>;
}

const openBell = async (page: Page) => {
  await page.getByRole("button", { name: BELL }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
};

const SHOTS: Shot[] = [
  {
    name: "01-req-started",
    lineage: { cr: PARENT({ followed_by: [BY_MEI] }), cards: [started()] },
    ready: "Mei Chen is changing your request in CR-1061",
  },
  {
    name: "02-req-self",
    lineage: { cr: PARENT({ followed_by: [OPEN_FOLLOW_UP] }), cards: [] },
    ready: "raised by you",
  },
  {
    name: "03-req-archived",
    lineage: {
      cr: PARENT({ followed_by: [{ ...ARCHIVED_FOLLOW_UP, requester: MEI, archived_by: MEI }] }),
      cards: [ARCHIVED],
    },
    ready: /^Paused: Mei Chen archived it/,
  },
  {
    name: "04-req-withdrawn",
    lineage: { cr: CAN_CHANGE({ followed_by: [WITHDRAWN_FOLLOW_UP] }), cards: [] },
    ready: "Contract v2 signed",
  },
  {
    name: "05-req-closed",
    lineage: { cr: CAN_CHANGE({ replaced: REPLACED_PART }), cards: [FOR_REQUESTER] },
    ready: "CR-1061 changes nothing you approved",
  },
  {
    name: "06-signer-part",
    lineage: { ...LENA, cr: CAN_CHANGE({ replaced: REPLACED_PART }), cards: [replaced()] },
    ready: "CR-1061 changes nothing Sales Operations signed",
  },
  {
    name: "07-signer-whole",
    lineage: { ...LENA, cr: PARENT({ replaced: REPLACED_WHOLE }), cards: [WHOLE] },
    ready: /^S9, “Credit posted on the payout date”/,
  },
  {
    name: "08-card-dismissed",
    lineage: { ...LENA, cr: CAN_CHANGE({ replaced: REPLACED_PART }), cards: [replaced()] },
    ready: "CR-1061 changes nothing Sales Operations signed",
    act: async (page) => {
      await page.getByRole("button", { name: "Dismiss", exact: true }).click();
      await expect(page.getByRole("button", { name: "Undo" })).toBeFocused();
    },
  },
  {
    name: "09-bell-mixed",
    lineage: { ...LENA, cr: CAN_CHANGE({ replaced: REPLACED_PART }), cards: [replaced()] },
    notices: [noticeItem(replaced())],
    inbox: MIXED_INBOX,
    ready: "CR-1061 changes nothing Sales Operations signed",
    act: openBell,
  },
  {
    name: "10-bell-notices",
    lineage: { cr: PARENT({ followed_by: [BY_MEI] }), cards: [started()] },
    notices: [noticeItem(started())],
    ready: "Mei Chen is changing your request in CR-1061",
    act: openBell,
  },
  {
    name: "11-bell-dismissed",
    lineage: { ...LENA, cr: CAN_CHANGE({ replaced: REPLACED_PART }), cards: [replaced()] },
    notices: [noticeItem(replaced())],
    inbox: MIXED_INBOX.slice(0, 1),
    ready: "CR-1061 changes nothing Sales Operations signed",
    act: async (page) => {
      await openBell(page);
      await page.getByRole("button", { name: /^Dismiss: CR-1061/ }).click();
      await expect(page.getByRole("dialog").getByRole("button", { name: "Undo" })).toBeFocused();
    },
  },
  {
    name: "12-bell-empty",
    lineage: { ...LENA, cr: CAN_CHANGE({ replaced: REPLACED_PART }), cards: [] },
    ready: "ERPNext replaced by",
    act: async (page) => {
      await openBell(page);
      await expect(page.getByText("Nothing waiting for you").first()).toBeVisible();
    },
  },
  {
    name: "13-bell-states",
    lineage: { ...LENA, cr: CAN_CHANGE({ replaced: REPLACED_PART }), cards: [] },
    notices: [noticeItem(replaced())],
    ready: "ERPNext replaced by",
    act: async (page) => {
      await expect(page.getByRole("button", { name: /, 1 new notice$/ })).toBeVisible();
    },
  },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

for (const shot of SHOTS)
  for (const size of WIDTHS)
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockLineage(page, shot.lineage);
      await mockNotices(page, { notices: shot.notices, inbox: shot.inbox });
      await page.goto(PAGE);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.act) await shot.act(page);
      await noAxeViolations(page);
      if (size.width < 400) {
        const overflows = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(overflows, `${shot.name} overflows at 390`).toBe(false);
      }
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });

const dismissals = (posts: { path: string; body: unknown }[]) =>
  posts.filter((p) => !p.path.endsWith("/seen"));

test("For you: Dismiss holds with Undo, Undo restores it, and the hold's end takes the bell row too", async ({
  page,
}) => {
  await mockLineage(page, { ...LENA, cr: PARENT(), cards: [replaced()] });
  const served = await mockNotices(page, { notices: [noticeItem(replaced())] });
  await page.goto(PAGE);
  const card = page.getByRole("region", {
    name: "CR-1061 changes nothing Sales Operations signed",
  });
  await expect(card.getByRole("link", { name: "Open CR-1061's contract v1" })).toHaveAttribute(
    "href",
    "/requests/contract/?cr=CR-1061&tab=overview&v=1",
  );
  await card.getByRole("button", { name: "Dismiss", exact: true }).click();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(card).toBeVisible();
  await expect(card.getByRole("heading").first()).toBeFocused(); // Undo returns to the card
  await card.getByRole("button", { name: "Dismiss", exact: true }).click();
  await expect(page.getByRole("button", { name: "Undo" })).toBeFocused();
  await expect(page.getByText("Dismissed", { exact: true })).toBeHidden({ timeout: 10_000 });
  await expect(card).toBeHidden();
  expect(dismissals(served.posts)).toEqual([
    { path: "/api/notices/502/dismiss", body: null },
    { path: "/api/notices/502/restore", body: null },
    { path: "/api/notices/502/dismiss", body: null },
  ]);
  await openBell(page);
  await expect(page.getByRole("dialog").getByText("Nothing waiting for you")).toBeVisible();
});

test("the bell: Dismiss holds the row with Undo, Undo restores it, and the hold's end removes it", async ({
  page,
}) => {
  await mockLineage(page, { ...LENA, cr: PARENT(), cards: [] });
  const served = await mockNotices(page, { notices: [noticeItem(replaced(), true)] });
  await page.goto(PAGE);
  await openBell(page);
  const bell = page.getByRole("dialog");
  const dismiss = bell.getByRole("button", {
    name: "Dismiss: CR-1061 changes nothing Sales Operations signed",
  });
  await dismiss.click();
  await bell.getByRole("button", { name: "Undo" }).click();
  await expect(dismiss).toBeVisible();
  await expect(dismiss).toBeFocused(); // Undo puts focus back on the row, never the page
  await dismiss.click();
  await page.mouse.move(1, 1); // the hold pauses while the pointer is over it
  await expect(bell.getByText("Dismissed", { exact: true })).toBeHidden({ timeout: 10_000 });
  await expect(bell.getByRole("link", { name: /changes nothing/ })).toHaveCount(0);
  await expect(bell.getByRole("heading", { name: "Updates" })).toBeFocused();
  expect(dismissals(served.posts)).toEqual([
    { path: "/api/notices/502/dismiss", body: null },
    { path: "/api/notices/502/restore", body: null },
    { path: "/api/notices/502/dismiss", body: null },
  ]);
});

test("the dot shows only with nothing waiting, and clears once the bell opens", async ({
  page,
}) => {
  await mockLineage(page, { ...LENA, cr: PARENT(), cards: [] });
  const served = await mockNotices(page, { notices: [noticeItem(replaced())] });
  await page.goto(PAGE);
  const trigger = page.getByRole("button", { name: BELL });
  await expect(trigger).toHaveAccessibleName("Updates in Commission FY27, 1 new notice");
  await expect(trigger.locator("span.rounded-full")).toHaveText("");
  await openBell(page);
  await page.keyboard.press("Escape");
  await expect(trigger).toHaveAccessibleName("Updates in Commission FY27");
  await expect(trigger.locator("span.rounded-full")).toHaveCount(0);
  // Seen is idempotent: dev's strict mode may send it twice.
  expect(served.posts.length).toBeGreaterThan(0);
  for (const post of served.posts)
    expect(post).toEqual({ path: "/api/notices/seen", body: { ids: [502] } });
});

test("with questions waiting, the number shows and the dot doesn't", async ({ page }) => {
  await mockLineage(page, { ...LENA, cr: PARENT(), cards: [] });
  await mockNotices(page, { notices: [noticeItem(replaced())], inbox: MIXED_INBOX });
  await page.goto(PAGE);
  const trigger = page.getByRole("button", { name: BELL });
  await expect(trigger).toHaveAccessibleName("Updates in Commission FY27, 2 waiting, 1 new notice");
  await expect(trigger.locator("span.rounded-full")).toHaveText("2");
});

test("the bell's question and notice times share one right edge, at every width", async ({
  page,
}) => {
  await mockLineage(page, { ...LENA, cr: PARENT(), cards: [] });
  await mockNotices(page, { notices: [noticeItem(replaced(), true)], inbox: MIXED_INBOX });
  for (const width of [1440, 880, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(PAGE);
    await openBell(page);
    const edges = await page
      .getByRole("dialog")
      .locator("ul ul time")
      .evaluateAll((times) => times.map((t) => Math.round(t.getBoundingClientRect().right)));
    expect(edges.length, `times at ${String(width)}`).toBe(3);
    expect(new Set(edges).size, `one right edge at ${String(width)}: ${edges.join(", ")}`).toBe(1);
  }
});

test("a notice row opens the parent's For you at its card", async ({ page }) => {
  await mockLineage(page, { cr: PARENT({ followed_by: [BY_MEI] }), cards: [started()] });
  await mockNotices(page, { notices: [noticeItem(started())] });
  await page.goto("/requests/?cr=CR-1042&tab=timeline");
  await openBell(page);
  await page
    .getByRole("dialog")
    .getByRole("link", { name: "Mei Chen is changing your request in CR-1061" })
    .click();
  await expect(page).toHaveURL(/tab=foryou/);
  await expect(
    page.getByRole("heading", { name: "Mei Chen is changing your request in CR-1061" }),
  ).toBeFocused();
});
