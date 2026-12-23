// The CR stage, Requests' stage cells and Archive (the cr-stage-cta design)
// against mocked API routes (PRD 12 §9): every state the notes name on For you, Simulate and one other
// tab, Requests' four lists, the More menu and both dialogs, with axe at 0 and no sideways scroll at
// 1440, 880 and 390, no "…" in a stage label or button, every time relative with the exact one in a
// title, and phone buttons at the touch height; then the flows: the jump to the card that commits a
// step, one primary per view, Try again in place, polling, and Archive and Unarchive.
import { expect, test, type Page } from "@playwright/test";
import { crList, summary } from "../test/cr-list";
import type { S } from "../test/fixtures";
import { act, stageAt } from "../test/stage";
import { contractWorld, mockContract } from "./fixtures/contract";
import { crWorld, mockRequests, type CrWorld } from "./fixtures/requests";
import { approveWorld, mockApprove, simWorld } from "./fixtures/approve";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const CR = "/requests/?cr=CR-1042";
const LENA = "lena.brandt";
const SOFIA_REF = { id: "per_sofia.lindqvist", display_name: "Sofia Lindqvist" };
const ARCHIVED = { by: SOFIA_REF, at: "2026-11-13T11:20:00Z" };
const SINCE = "2026-11-13T09:41:00Z";

const bar = (page: Page) => page.getByRole("group", { name: "Where CR-1042 is" });
/** The stage's line, not its polite region's copy of it. */
const line = (page: Page, text: string) =>
  bar(page).locator("p:not([role=status])", { hasText: text }).first();
/** The page's primaries: accent buttons and links (a tab's count badge isn't one). */
const primaries = (page: Page) => page.locator("a.bg-accent:visible, button.bg-accent:visible");

const ROWS: Record<string, { world: Partial<CrWorld>; label: string }> = {
  "1-archived": { world: { archived: ARCHIVED }, label: "Archived by you" },
  "5-on-hold": {
    world: { logiq: "cancelled", cancelledAt: "2026-11-13T09:05:06Z" },
    label: "On hold: you stopped LOGIQ",
  },
  "6-reading": { world: { logiq: "understand" }, label: "LOGIQ is reading the request" },
  "8-questions": { world: { user: LENA }, label: "LOGIQ asks you" },
  "11-protolab-failed": {
    world: { stage: "decided", stageHints: { simulation: "failed" } },
    label: "PROTOLAB's run didn't finish",
  },
  "13-approve": {
    world: { stage: "decided" },
    label: "PROTOLAB's results are ready for you to approve",
  },
  "15-sign": {
    world: {
      user: LENA,
      crStage: stageAt({
        step: "contract",
        state: "action",
        label: "Contract v2 is ready for Finance to sign",
        detail: "You sign for Finance · 0 of 2 signed",
        since_lead: "sent",
        since: SINCE,
        agent: "PACTIQ",
        action: act("Sign contract v2", {
          tab: "contract",
          at: "sign",
          contract_version: 2,
          primary: true,
        }),
      }),
    },
    label: "Contract v2 is ready for Finance to sign",
  },
  "18-waiting-signatures": {
    world: {
      crStage: stageAt({
        step: "contract",
        state: "waiting",
        label: "Waiting on Finance and Engineering to sign",
        detail: "0 of 2 signed · contract v2",
        since_lead: "sent",
        since: SINCE,
        action: act("Open contract v2", { tab: "contract", contract_version: 2 }),
      }),
    },
    label: "Waiting on Finance and Engineering to sign",
  },
  "19-signed": {
    world: {
      crStage: stageAt({
        step: "contract",
        state: "done",
        label: "Contract v2 signed",
        detail: "Approved for development · Finance and Engineering signed",
        since: SINCE,
        action: act("Open contract v2", { tab: "contract", contract_version: 2 }),
      }),
    },
    label: "Contract v2 signed",
  },
};

const WIDTHS = [1440, 880, 390];

/** Wait until the dialog's entrance has finished, so axe reads its real colours. */
async function settled(page: Page) {
  await page.waitForFunction(() =>
    document
      .getAnimations()
      .every(
        (a) =>
          a.playState !== "running" ||
          !(a.effect as KeyframeEffect | null)?.target?.closest(
            "[role=dialog], [data-slot=modal-backdrop], [role=menu]",
          ),
      ),
  );
}

/** The checks every stage shot shares: axe, no sideways scroll, no "…" in a label or button, every
 * time relative with the exact one in its title, and the touch height under 40rem. */
async function checkStage(page: Page, width: number) {
  await noAxeViolations(page);
  const overflows = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflows, `overflows horizontally at ${String(width)}`).toBe(false);
  const words = await bar(page).locator("p:not([role=status]), a, button").allTextContents();
  expect(words.filter((w) => w.includes("…"))).toEqual([]);
  for (const time of await bar(page).locator("time").all()) {
    await expect(time).toHaveAttribute("title", /\d{4}, \d\d:\d\d/);
    await expect(time).not.toHaveText(/\d{4}-\d\d/);
  }
  if (width < 640) {
    for (const button of await bar(page).locator("#stage-actions a, #stage-actions button").all()) {
      const box = await button.boundingBox();
      expect(box?.height).toBe(44);
    }
  }
}

for (const [name, row] of Object.entries(ROWS)) {
  for (const tab of ["foryou", "simulate", "impact"]) {
    for (const width of WIDTHS) {
      test(`row ${name} on ${tab} at ${String(width)}: 0 axe violations`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 });
        await mockRequests(page, crWorld(row.world));
        await page.goto(`${CR}&tab=${tab}`);
        await expect(line(page, row.label)).toBeVisible();
        await checkStage(page, width);
      });
    }
  }
}

test("the stage bar sits between the request and the tabs, at 52rem, the same height on every tab", async ({
  page,
}) => {
  await mockRequests(page, crWorld({ stage: "decided" }));
  const heights: number[] = [];
  for (const tab of ["foryou", "simulate", "impact", "timeline"]) {
    await page.goto(`${CR}&tab=${tab}`);
    await expect(line(page, "ready for you to approve")).toBeVisible();
    const box = await bar(page).boundingBox();
    const title = await page.getByRole("heading", { level: 1 }).boundingBox();
    const tabs = await page.getByRole("tablist", { name: "CR-1042 tabs" }).boundingBox();
    expect(box && title && tabs).toBeTruthy();
    if (!box || !title || !tabs) return;
    expect(box.y).toBeGreaterThan(title.y + title.height);
    expect(box.y + box.height).toBeLessThanOrEqual(tabs.y);
    expect(box.width).toBeLessThanOrEqual(52 * 16);
    heights.push(Math.round(box.height));
  }
  expect(new Set(heights).size).toBe(1);
});

test("the requester's stage button says where it goes: Review in Simulate off Simulate, Go to approval on it", async ({
  page,
}) => {
  await mockRequests(page, crWorld({ stage: "decided" }));
  await page.goto(CR);
  // It only opens Simulate, so it never promises the approval itself.
  const approve = bar(page).getByRole("link", { name: "Review in Simulate" });
  await expect(page.getByText(/Review in Simulate, at the top, takes you there/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Approve the behaviour" })).toHaveCount(0);
  await expect(primaries(page)).toHaveCount(1);
  await expect(approve).toHaveClass(/bg-accent/);
  const right = await approve.evaluate((el) => Math.round(el.getBoundingClientRect().right));
  await approve.click();
  await expect(page).toHaveURL(/tab=simulate/);
  await expect(page.getByRole("heading", { name: "Approve the behaviour" })).toBeFocused();
  await expect(page).not.toHaveURL(/at=/);
  // Beside Simulate's own Approve the behaviour (the one primary), it names the jump.
  const there = bar(page).getByRole("link", { name: "Go to approval" });
  await expect(there).not.toHaveClass(/bg-accent/);
  await expect(bar(page).getByRole("link", { name: "Approve the behaviour" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Approve the behaviour" })).toHaveClass(
    /bg-accent/,
  );
  await expect(primaries(page)).toHaveCount(1);
  // The slot keeps its right edge between tabs.
  expect(await there.evaluate((el) => Math.round(el.getBoundingClientRect().right))).toBe(right);
  // Clicked on Simulate, it jumps to the same card.
  await page.getByRole("tab", { name: "Simulate" }).focus();
  await there.click();
  await expect(page.getByRole("heading", { name: "Approve the behaviour" })).toBeFocused();
});

for (const tab of ["simulate", "timeline"] as const)
  test(`the stage bar on ${tab}: 0 axe violations, a screenshot when SHOTS_DIR is set`, async ({
    page,
  }) => {
    await mockRequests(page, crWorld({ stage: "decided" }));
    await page.goto(`${CR}&tab=${tab}`);
    const name = tab === "simulate" ? "Go to approval" : "Review in Simulate";
    await expect(bar(page).getByRole("link", { name })).toBeVisible();
    await noAxeViolations(page);
    const dir = process.env.SHOTS_DIR;
    if (dir) await bar(page).screenshot({ path: `${dir}/12-stage-bar-${tab}-1440.png` });
  });

test("questions: Go to the question is secondary on For you and focuses it; Review in For you is primary on Impact", async ({
  page,
}) => {
  await mockRequests(page, crWorld({ user: LENA }));
  await page.goto(CR);
  const answer = bar(page).getByRole("link", { name: "Go to the question" });
  await expect(answer).not.toHaveClass(/bg-accent/);
  await expect(page.getByRole("button", { name: "Send answer" })).toBeVisible();
  await answer.click();
  await expect(page.getByRole("heading", { name: /rate once a rep's quarter/ })).toBeFocused();
  await page.goto(`${CR}&tab=impact`);
  await expect(bar(page).getByRole("link", { name: "Review in For you" })).toHaveClass(/bg-accent/);
});

test("a signer's Sign contract lands on the Contract page's Sign card", async ({ page }) => {
  await mockContract(page, contractWorld({ state: "signing", user: "tomas.ferreira" }));
  await page.goto("/requests/contract/?cr=CR-1061&tab=overview&v=1&at=sign");
  await expect(page.getByRole("heading", { name: /^Sign v1/ })).toBeFocused();
  await expect(page).not.toHaveURL(/at=sign/);
});

test("running stages show no next step; the time ticks unannounced and the spinner stops under reduced motion", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await mockRequests(page, crWorld({ logiq: "understand", user: "kenji.watanabe" }));
  await page.goto(CR);
  await expect(line(page, "LOGIQ is reading the request")).toBeVisible();
  await expect(bar(page).getByRole("link")).toHaveCount(0);
  await expect(bar(page).getByRole("button")).toHaveCount(0);
  const timer = bar(page).getByRole("timer");
  const first = await timer.textContent();
  await expect(timer).not.toHaveText(first ?? "", { timeout: 3000 });
  // The timer is in no live region; the step's spinner doesn't spin.
  await expect(
    bar(page).locator("[aria-live] [role=timer], [role=status] [role=timer]"),
  ).toHaveCount(0);
  const spin = bar(page).locator("li[aria-current=step] svg");
  expect(await spin.evaluate((el) => getComputedStyle(el).animationName)).toBe("none");
});

test("Try again confirms in place; Esc returns focus; the failed card has no Try again of its own", async ({
  page,
}) => {
  const world = crWorld({ stage: "failed" });
  await mockRequests(page, world);
  await page.goto(CR);
  await expect(
    page.getByText("Try again or Edit request, at the top, starts it again."),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(1);
  const tryAgain = bar(page).getByRole("button", { name: "Try again" });
  await tryAgain.click();
  await expect(bar(page).getByRole("group", { name: /Run LOGIQ again\?/ })).toBeVisible();
  await expect(bar(page).getByRole("button", { name: "Run again" })).toBeFocused();
  await noAxeViolations(page);
  await page.keyboard.press("Escape");
  await expect(tryAgain).toBeFocused();
  await tryAgain.click();
  await bar(page).getByRole("button", { name: "Run again" }).click();
  await expect(line(page, "LOGIQ is reading the request")).toBeVisible();
});

test("Simulate's failed banner points at the stage's Try again and has no button of its own", async ({
  page,
}) => {
  await mockApprove(page, simWorld({ state: "error" }), approveWorld());
  await page.goto("/requests/?cr=CR-1061&tab=simulate");
  await expect(page.getByText(/Try again is at the top of the page\./)).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(1);
  await expect(
    page
      .getByRole("group", { name: "Where CR-1061 is" })
      .getByRole("button", { name: "Try again" }),
  ).toBeVisible();
});

/** Requests rows: one each in a mix of stages, served for the list asked. */
async function serveRows(page: Page, rows: S["CrSummary"][], seen: string[] = []) {
  await page.route("**/api/projects/*/crs*", (route) => {
    seen.push(new URL(route.request().url()).search);
    return route.fulfill({ json: crList(rows) });
  });
}

const row = (id: string, title: string, stage: ReturnType<typeof stageAt>) =>
  summary({
    id,
    title,
    status_at: SINCE,
    risk: { level: 3, label: "Medium", phase: "final" },
    stage,
  });
const APPROVE_ROW = row(
  "CR-1043",
  "From Q2, the accelerator above 120% of quota rises to 2x.",
  stageAt({
    step: "approve",
    state: "action",
    label: "PROTOLAB's results are ready for you to approve",
    action: act("Approve the behaviour", { tab: "simulate", at: "approve", primary: true }),
  }),
);
const RUNNING_ROW = row(
  "CR-1044",
  "Split commission 60/40 when two reps share a deal.",
  stageAt({ step: "simulate", state: "running", label: "PROTOLAB is simulating" }),
);

const LISTS = {
  "": "My requests",
  "?list=involved": "Involved",
  "?list=completed": "Completed",
  "?list=archived": "Archived",
};

for (const [list, title] of Object.entries(LISTS)) {
  for (const width of WIDTHS) {
    test(`Requests ${list || "mine"} at ${String(width)}: 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await mockRequests(page, crWorld({}));
      await serveRows(page, [APPROVE_ROW, RUNNING_ROW]);
      await page.goto(`/requests/${list}`);
      await expect(page.getByRole("heading", { name: title })).toBeVisible();
      await noAxeViolations(page);
      const overflows = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(overflows).toBe(false);
    });
  }
}

test("Requests rows: your step's words with the Needs you tag, one link to For you, and polling while a row runs", async ({
  page,
}) => {
  await page.clock.install();
  await mockRequests(page, crWorld({}));
  const seen: string[] = [];
  await serveRows(page, [APPROVE_ROW, RUNNING_ROW], seen);
  await page.goto("/requests/");
  const mine = page.getByRole("listitem").filter({ hasText: "accelerator" });
  await expect(mine).toContainText("Needs youStep 3 of 4, Approve: Approve the behaviour");
  await expect(
    page.getByRole("listitem").filter({ hasText: "Split commission" }),
  ).not.toContainText("Needs you");
  await expect(mine.getByRole("link")).toHaveAttribute("href", "/requests/?cr=CR-1043&tab=foryou");
  await expect(mine.getByRole("button")).toHaveCount(0);
  await expect(page.getByText("2 requests", { exact: true })).toBeVisible();
  const before = seen.length;
  await page.clock.runFor(15_000);
  await expect.poll(() => seen.length).toBeGreaterThan(before);
});

test("Requests don't poll with no running row; Withdrawn reads on Completed", async ({ page }) => {
  await page.clock.install();
  await mockRequests(page, crWorld({}));
  const seen: string[] = [];
  const withdrawn = row(
    "CR-1036",
    "Stop paying commission on deals booked in the last week of the year.",
    stageAt({ step: "approve", state: "stopped", label: "Withdrawn by Sofia Lindqvist" }),
  );
  await serveRows(page, [withdrawn], seen);
  await page.goto("/requests/?list=completed");
  await expect(page.getByText("Withdrawn by Sofia Lindqvist")).toBeVisible();
  const before = seen.length;
  await page.clock.runFor(45_000);
  expect(seen.length).toBe(before);
});

test("Archive: More for the requester, a dialog, then Archived everywhere; Unarchive brings LOGIQ back stopped", async ({
  page,
}) => {
  const world = crWorld({ logiq: "understand" });
  await mockRequests(page, world);
  await page.goto(CR);
  const more = bar(page).getByRole("button", { name: "More for CR-1042" });
  await more.click();
  await expect(page.getByRole("menu")).toBeVisible();
  await settled(page);
  await noAxeViolations(page);
  await page.keyboard.press("Escape");
  await expect(more).toBeFocused();
  await more.click();
  await page.getByRole("menuitem", { name: "Archive request" }).click();
  const dialog = page.getByRole("dialog", { name: "Archive CR-1042?" });
  await expect(dialog.getByRole("button", { name: "Keep it open" })).toBeFocused();
  await expect(dialog).toContainText("LOGIQ stops now. After you unarchive, run it again.");
  await settled(page);
  await noAxeViolations(page);
  await dialog.getByRole("button", { name: "Archive" }).click();
  await expect(line(page, "Archived by you")).toBeVisible();
  await expect(page.getByText(/Unarchive, at the top, brings it back\./)).toBeVisible();
  await expect(bar(page).getByRole("button", { name: "Unarchive" })).toBeFocused();
  await expect(more).toHaveCount(0);
  // It leaves My requests and shows on Archived.
  await page.goto("/requests/");
  await expect(page.getByText("No open requests of yours")).toBeVisible();
  await page.goto("/requests/?list=archived");
  await expect(page.getByText("Archived by you · at Understand")).toBeVisible();
  // Back on the request: Unarchive confirms in its own dialog.
  await page.goto(CR);
  await bar(page).getByRole("button", { name: "Unarchive" }).click();
  const back = page.getByRole("dialog", { name: "Unarchive CR-1042?" });
  await expect(back.getByRole("button", { name: "Keep it archived" })).toBeFocused();
  await settled(page);
  await noAxeViolations(page);
  await back.getByRole("button", { name: "Unarchive" }).click();
  await expect(line(page, "LOGIQ stopped when you archived this")).toBeVisible();
  await expect(bar(page).getByRole("button", { name: "Run again as written" })).toHaveClass(
    /bg-accent/,
  );
});

test("Archive at 390: the dialog's buttons stack, the commit on top", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockRequests(page, crWorld({}));
  await page.goto(CR);
  await bar(page).getByRole("button", { name: "More for CR-1042" }).click();
  await page.getByRole("menuitem", { name: "Archive request" }).click();
  const dialog = page.getByRole("dialog", { name: "Archive CR-1042?" });
  await expect(dialog).toBeVisible();
  await settled(page);
  const commit = await dialog.getByRole("button", { name: "Archive" }).boundingBox();
  const safe = await dialog.getByRole("button", { name: "Keep it open" }).boundingBox();
  expect(commit && safe && commit.y < safe.y).toBe(true);
  expect(commit?.height).toBe(44);
  await noAxeViolations(page);
});

test("an archived request for someone involved: no More, no Unarchive, questions read only", async ({
  page,
}) => {
  await mockRequests(page, crWorld({ user: LENA, archived: ARCHIVED }));
  await page.goto(CR);
  await expect(line(page, "Archived by Sofia Lindqvist")).toBeVisible();
  await expect(bar(page).getByRole("button")).toHaveCount(0);
  await expect(page.getByText(/Only Sofia Lindqvist can unarchive it\./)).toBeVisible();
  await expect(page.getByRole("heading", { name: /rate once a rep's quarter/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Send answer" })).toHaveCount(0);
  await noAxeViolations(page);
});

test("a PROTOLAB run Archive stopped reads didn't finish, with Try again, after Unarchive", async ({
  page,
}) => {
  const world = crWorld({ stage: "decided", stageHints: { simulation: "running" } });
  await mockRequests(page, world);
  await page.goto(CR);
  await expect(line(page, "PROTOLAB is simulating")).toBeVisible();
  await bar(page).getByRole("button", { name: "More for CR-1042" }).click();
  await page.getByRole("menuitem", { name: "Archive request" }).click();
  await expect(page.getByRole("dialog", { name: "Archive CR-1042?" })).toContainText(
    "PROTOLAB stops now.",
  );
  await page.getByRole("button", { name: "Archive" }).click();
  await expect(line(page, "Archived by you")).toBeVisible();
  await bar(page).getByRole("button", { name: "Unarchive" }).click();
  await page
    .getByRole("dialog", { name: "Unarchive CR-1042?" })
    .getByRole("button", { name: "Unarchive" })
    .click();
  await expect(line(page, "PROTOLAB's run didn't finish")).toBeVisible();
  await expect(bar(page).getByRole("button", { name: "Try again" })).toBeVisible();
});

for (const width of [1440, 390]) {
  for (const open of ["menu", "archive", "unarchive"] as const) {
    test(`the More menu and dialogs at ${String(width)}: ${open} open, 0 axe violations`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await mockRequests(page, crWorld(open === "unarchive" ? { archived: ARCHIVED } : {}));
      await page.goto(CR);
      if (open === "unarchive") {
        await bar(page).getByRole("button", { name: "Unarchive" }).click();
        await expect(page.getByRole("dialog", { name: "Unarchive CR-1042?" })).toBeVisible();
      } else {
        await bar(page).getByRole("button", { name: "More for CR-1042" }).click();
        await expect(page.getByRole("menu")).toBeVisible();
        if (open === "archive") {
          await page.getByRole("menuitem", { name: "Archive request" }).click();
          await expect(page.getByRole("dialog", { name: "Archive CR-1042?" })).toBeVisible();
        }
      }
      await settled(page);
      await noAxeViolations(page);
      const overflows = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(overflows).toBe(false);
    });
  }
}
