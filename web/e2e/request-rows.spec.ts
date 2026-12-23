// Request rows (the request-rows design),
// on Requests' four tabs and Home's Recent, against mocked API
// routes (PRD 12 §9): long titles, long status words, no risk, and running and failed rows. No pips,
// no risk badge, no "provisional". Requests is one flat list a tab; a row that needs you (a failed run
// with Try again counts) carries the Needs you tag in its status line. From a 44rem list (1440, 880)
// each row's ID, time and risk sit in their own tracks on row 1 beside the title, each at one x down
// the list under its column label, the tagged rows' too; at 390 it is the two-line row: the title,
// then the status with the risk in its fixed column. Home's Recent keeps the two-line row and its
// groups, Needs you then In progress. Involved and Archived add "Raised by … · Involves …"; each tab's
// rows are its own kind. Everywhere: the time and ID never break inside, nothing scrolls sideways, the
// card starts on the h1's and tab bar's edge, and axe is 0. Home shows 3 rows in grouped order, then
// Show more adds 10 at a time. SHOTS_DIR saves each state.
import { expect, test, type Page } from "@playwright/test";
import { crList, summary } from "../test/cr-list";
import { act, stageAt } from "../test/stage";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const SINCE = "2026-11-13T09:41:00Z";
const MEDIUM = { level: 3, label: "Medium" as const, phase: "final" as const };

const row = (id: string, title: string, stage: ReturnType<typeof stageAt>) =>
  summary({ id, title, status_at: SINCE, risk: MEDIUM, stage });
const withRisk = (r: ReturnType<typeof row>, risk: ReturnType<typeof row>["risk"]) => ({
  ...r,
  risk,
});

const ROWS = [
  {
    ...row(
      "CR-1042",
      "Pay 8% commission on closed deals, net of customer credits, from next quarter, which its owners in Finance and Sales Ops still have to agree on before the plan locks.",
      stageAt({
        step: "approve",
        state: "action",
        label: "PROTOLAB's results are ready for you to approve",
        action: act("Approve the behaviour", { tab: "simulate", at: "approve", primary: true }),
      }),
    ),
    raised_by: { id: "p-1", display_name: "Sofia Lindqvist" },
    departments: [
      { id: "d-1", name: "Finance" },
      { id: "d-2", name: "Sales Ops" },
    ],
  },
  withRisk(
    row(
      "CR-1043",
      "From Q2, the accelerator above 120% of quota rises to 2x.",
      stageAt({ step: "simulate", state: "running", label: "PROTOLAB is simulating" }),
    ),
    { level: 4, label: "High", phase: "final" },
  ),
  withRisk(
    row(
      "CR-1049",
      "Pay the new-logo bonus only on deals with a signed order form.",
      stageAt({
        step: "understand",
        state: "failed",
        label: "LOGIQ didn't finish reading the request",
        action: act("Try again", { kind: "retry", primary: true }),
      }),
    ),
    // The widest mark: "5 · Very High" ("provisional" never shows on a row).
    { level: 5, label: "Very High", phase: "provisional" },
  ),
  withRisk(
    row(
      "CR-1050",
      "Move commission calculation out of the planning model into a dedicated comp platform.",
      stageAt({
        step: "contract",
        state: "waiting",
        label: "Waiting on Finance, Engineering and Sales Operations to sign contract v2",
        action: act("Open contract v2", { tab: "contract", contract_version: 2 }),
      }),
    ),
    { level: 2, label: "Low", phase: "provisional" },
  ),
  withRisk(
    row(
      "CR-1052",
      "Split commission 60/40 when two reps share a deal.",
      stageAt({ step: "understand", state: "running", label: "LOGIQ is reading the request" }),
    ),
    null,
  ),
];

/** 15 more, for Show more: 3 shown, then 13, then all 20. */
const MANY = [
  ...ROWS,
  ...Array.from({ length: 15 }, (_, i) =>
    row(
      `CR-11${String(i).padStart(2, "0")}`,
      `Synthetic request ${String(i + 1)}: cap the quarterly SPIF at the plan's target.`,
      stageAt({ step: "simulate", state: "waiting", label: "Waiting on answers from Sales Ops" }),
    ),
  ),
];

type Row = ReturnType<typeof row>;
const BY = {
  raised_by: { id: "p-1", display_name: "Sofia Lindqvist" },
  departments: [
    { id: "d-1", name: "Finance" },
    { id: "d-2", name: "Sales Ops" },
  ],
};
/** Each tab's rows, as its list would hold them: Involved's are raised by someone, with the
 * departments they involve; Completed's are closed; Archived's say who archived them, with the
 * closed mark. The titles, risks and order stay ROWS', so the edges compare like for like. */
const DONE = [
  "Contract v1 signed",
  "Contract v2 signed · in development",
  "Withdrawn by Sofia Lindqvist",
  "Approved for development",
  "Closed by Sofia Lindqvist",
];
const BY_LIST: Record<string, Row[]> = {
  mine: ROWS,
  involved: ROWS.map((r) => ({ ...r, ...BY })),
  completed: ROWS.map((r, i) => ({
    ...r,
    needs_you: false,
    status: "approved_for_dev",
    // Withdrawn and closed requests are stopped (the minus circle); the rest are done.
    stage: stageAt({
      step: "contract",
      state: i === 2 || i === 4 ? "stopped" : "done",
      label: DONE[i] ?? "Contract v1 signed",
    }),
  })),
  archived: ROWS.map((r, i) => ({
    ...r,
    ...BY,
    needs_you: false,
    stage: stageAt({
      step:
        (["approve", "simulate", "understand", "contract", "understand"] as const)[i] ??
        "understand",
      state: "stopped",
      label: "Archived by you",
    }),
  })),
};

async function serve(page: Page, rows: Row[]) {
  await mockRequests(page, crWorld({}));
  await page.route("**/api/projects/*/crs*", (route) =>
    route.request().method() === "GET" ? route.fulfill({ json: crList(rows) }) : route.fallback(),
  );
}

/** Each row's title, line 2 (status), its ID, time and risk cells, in page pixels. */
async function edges(page: Page) {
  return page.locator("[data-cr]").evaluateAll((items) =>
    items.map((li) => {
      const title = li.querySelector(":scope > a");
      const status = li.querySelector(":scope > p");
      const risk = li.querySelector(":scope > [id$='-r']");
      const id = li.querySelector(":scope > [data-col=id]");
      const time = li.querySelector(":scope > [data-col=time]");
      const box = (e: Element | null | undefined) => e?.getBoundingClientRect() ?? new DOMRect();
      const pad = parseFloat(getComputedStyle(li).paddingRight);
      const lines = (e: Element | null | undefined) => e?.getClientRects().length ?? 0;
      const shown = (e: Element | null) => Boolean(e && box(e).width > 0);
      const t = box(title);
      const s = box(status);
      const r = box(risk);
      return {
        title: Math.round(t.left),
        titleTop: Math.round(t.top),
        status: Math.round(s.left),
        statusTop: Math.round(s.top),
        risk: Math.round(r.left),
        riskTop: Math.round(r.top),
        riskRight: Math.round(r.right),
        riskWidth: risk?.scrollWidth ?? 0,
        riskBox: Math.round(r.width),
        rowRight: Math.round(box(li).right - pad),
        columns: shown(id),
        id: Math.round(box(id).left),
        idTop: Math.round(box(id).top),
        time: Math.round(box(time).left),
        timeTop: Math.round(box(time).top),
        timeLines: lines((shown(time) ? time : status)?.querySelector("time")),
        idLines: lines(shown(id) ? id : status?.querySelector("[translate=no]")),
      };
    }),
  );
}

/** From a 44rem list: the column labels' x, as the strip draws them. */
async function labels(page: Page) {
  return page
    .locator(":has(> [role=status]) + [aria-hidden=true] > span")
    .evaluateAll((spans) => spans.map((s) => Math.round(s.getBoundingClientRect().left)));
}

async function checkAligned(page: Page, width: number, columns = false) {
  const rows = await edges(page);
  expect(rows.length).toBeGreaterThan(1);
  const one = (key: keyof (typeof rows)[number], what: string) => {
    expect(new Set(rows.map((r) => r[key])).size, what).toBe(1);
  };
  one("title", "every title starts at one x");
  one("status", "every status starts at one x");
  one("risk", "every risk mark starts at one x, with or without a risk");
  for (const r of rows) {
    expect(r.columns, `columns from a 44rem list at ${String(width)}`).toBe(columns);
    expect(r.risk, "the risk is right of the status").toBeGreaterThan(r.status);
    if (columns) {
      // Row 1: the ID, the time and the risk beside the title, each a few px from its top.
      for (const top of [r.idTop, r.timeTop, r.riskTop])
        expect(Math.abs(top - r.titleTop), "the cells sit on the title's line").toBeLessThan(6);
      expect(r.id, "the ID is right of the title's column").toBeGreaterThan(r.status);
      expect(r.time, "the time is right of the ID").toBeGreaterThan(r.id);
      expect(r.risk, "the risk is right of the time").toBeGreaterThan(r.time);
    } else expect(r.riskTop, "status and risk share line 2").toBe(r.statusTop);
    expect(r.riskRight, "the risk column ends on the row's padding").toBeLessThanOrEqual(
      r.rowRight,
    );
    expect(r.riskWidth, "the mark fits its track").toBeLessThanOrEqual(r.riskBox);
    expect(r.timeLines, "the time never breaks").toBe(1);
    expect(r.idLines, "the ID never breaks").toBe(1);
  }
  if (columns) {
    one("id", "every ID starts at one x");
    one("time", "every time starts at one x");
    // The labels sit on the cells' own tracks: ID, Updated, Risk.
    expect(await labels(page)).toEqual([rows[0]?.id, rows[0]?.time, rows[0]?.risk]);
  }
  const overflows = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflows, `overflows horizontally at ${String(width)}`).toBe(false);
}

/** The card starts on the page header's and the tab bar's left edge (DESIGN.md, principle 1). */
async function checkCardEdge(page: Page) {
  const left = async (l: ReturnType<Page["locator"]>) =>
    Math.round((await l.first().boundingBox())?.x ?? -1);
  const h1 = await left(page.getByRole("heading", { level: 1 }));
  // Where the tabs start, unscrolled and inside the list's padding: on a phone the bar bleeds to the
  // viewport so it can scroll, and pads its first tab back onto the page's edge.
  const tabs = await page.getByRole("tablist").evaluate((list) => {
    const scroller = list.parentElement;
    const pad = parseFloat(getComputedStyle(list).paddingLeft);
    return Math.round(list.getBoundingClientRect().left + (scroller?.scrollLeft ?? 0) + pad);
  });
  const card = await left(page.locator("[data-cr]").first().locator("xpath=ancestor::section[1]"));
  expect(tabs, "the tab list starts on the h1's edge").toBe(h1);
  expect(card, "the card starts on the h1's edge").toBe(h1);
}

const shot = async (page: Page, name: string) => {
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/${name}.png`, fullPage: true });
};

const WIDTHS = [1440, 880, 390];
const LISTS = {
  mine: { query: "", title: "My requests", tagged: 2, who: false },
  involved: { query: "?list=involved", title: "Involved", tagged: 2, who: true },
  completed: { query: "?list=completed", title: "Completed", tagged: 0, who: false },
  archived: { query: "?list=archived", title: "Archived", tagged: 0, who: true },
};

for (const width of WIDTHS) {
  for (const [name, list] of Object.entries(LISTS)) {
    test(`Requests ${name} at ${String(width)}: rows line up, 0 axe violations`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await serve(page, BY_LIST[name] ?? ROWS);
      await page.goto(`/requests/${list.query}`);
      await expect(page.getByRole("heading", { name: list.title })).toBeAttached();
      await expect(page.getByText("5 requests", { exact: true })).toBeVisible();
      // One flat list: no Needs you or In progress groups; the tag marks a row that needs you.
      await expect(page.locator("[role=group][aria-labelledby]")).toHaveCount(0);
      const tagged = page.locator("[data-cr] > p").filter({ hasText: /^Needs you/ });
      await expect(tagged).toHaveCount(list.tagged);
      if (list.tagged) await expect(tagged.nth(1)).toContainText("LOGIQ didn't finish");
      await expect(
        page.locator("[data-cr] > p", { hasText: /^Raised by Sofia Lindqvist/ }),
      ).toHaveCount(list.who ? 5 : 0);
      if (list.who)
        await expect(
          page.locator("[data-cr] > p").filter({ hasText: "Raised by" }).first(),
        ).toHaveText("Raised by Sofia Lindqvist · Involves Finance and Sales Ops");
      if (name === "archived")
        await expect(page.locator("[data-cr]").first()).toContainText(
          "Archived by you · at Approve",
        );
      await checkCardEdge(page);
      await expect(page.locator("[data-cr]").getByText("provisional")).toHaveCount(0);
      await checkAligned(page, width, width > 390);
      await noAxeViolations(page);
      await shot(page, `requests-${name}-${String(width)}`);
    });
  }

  test(`Home's Recent at ${String(width)}: rows line up, 3 shown, 0 axe violations`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await serve(page, MANY);
    await page.goto("/");
    const recent = page.getByRole("region", { name: "Recent" });
    await expect(recent.getByText("20 requests", { exact: true })).toBeVisible();
    await expect(recent.locator("[data-cr]")).toHaveCount(3);
    // Grouped order: both of Needs you first, then the newest In progress.
    const order = await recent
      .locator("[data-cr]")
      .evaluateAll((els) => els.map((el) => el.getAttribute("data-cr")));
    expect(order).toEqual(["CR-1042", "CR-1049", "CR-1043"]);
    await expect(recent.getByRole("group", { name: "Needs you, 2" })).toBeVisible();
    await expect(recent.getByRole("group", { name: "In progress, 18" })).toBeVisible();
    await checkAligned(page, width);
    await noAxeViolations(page);
    await shot(page, `home-recent-${String(width)}`);
  });
}

for (const width of WIDTHS)
  test(`Home's Show more at ${String(width)} adds 10 at a time, moves focus to the first new row and says how many show`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await serve(page, MANY);
    await page.goto("/");
    const recent = page.getByRole("region", { name: "Recent" });
    await expect(recent.locator("[data-cr]")).toHaveCount(3);
    const more = recent.getByRole("button", { name: "Show more" });
    await more.focus();
    await page.keyboard.press("Enter");
    await expect(recent.locator("[data-cr]")).toHaveCount(13);
    await expect(recent.getByRole("link", { name: /Move commission calculation/ })).toBeFocused();
    await expect(recent.getByRole("status")).toHaveText("Showing 13 of 20");
    await expect(recent.getByRole("group", { name: "In progress, 18" })).toBeVisible();
    await checkAligned(page, width);
    await shot(page, `home-recent-more-${String(width)}`);
    await more.click();
    await expect(recent.locator("[data-cr]")).toHaveCount(20);
    await expect(recent.getByRole("status")).toHaveText("Showing 20 of 20");
    await expect(more).toHaveCount(0);
    await checkAligned(page, width);
    await noAxeViolations(page);
  });
