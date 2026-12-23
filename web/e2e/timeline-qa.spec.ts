// QA for the Timeline, against mocked API
// routes (PRD 12 §9): an editor's and a viewer's business view (no cost, no expand, no call
// trigger, every scene), relative times (each shown only where it changes, every row's still read
// to screen readers), and the admin's call dialog (keyboard open, a focus trap both ways, Escape,
// focus back on the call, a long output scrolling inside the dialog, 390 px) with axe at 0 in each
// state: loaded, loading, failed.
import { expect, test, type Page } from "@playwright/test";
import { NOW, type Scene } from "../test/timeline-scenes";
import { callDetail } from "../test/timeline-calls";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const TIMELINE = "/requests/?cr=CR-1042&tab=timeline";
const SIM53 = /^PROTOLAB simulated( ·)? 13 minutes 24 seconds/;
const CALL = "Run 1 · logic, workhorse: view input and output";
const SCENES: Scene[] = ["failed", "running", "waits"];

async function go(
  page: Page,
  opts: { timeline: Scene; user?: string; callFails?: boolean; width?: number },
) {
  await page.setViewportSize({ width: opts.width ?? 1440, height: 900 });
  await mockRequests(
    page,
    crWorld({
      timeline: opts.timeline,
      user: opts.user ?? "sofia.lindqvist",
      ...(opts.callFails ? { callFails: true } : {}),
    }),
  );
  await page.clock.setFixedTime(new Date(NOW));
  await page.goto(TIMELINE);
  await expect(page.getByRole("list", { name: "Events, newest first" })).toBeVisible();
}

async function showAll(page: Page) {
  const more = page.getByRole("button", { name: /earlier events?/ });
  if (await more.count()) await more.click();
}

async function openCall(page: Page) {
  const step = page.getByRole("button", { name: SIM53 });
  await step.focus();
  await page.keyboard.press("Enter");
  await expect(step).toHaveAttribute("aria-expanded", "true");
  const call = page.getByRole("button", { name: CALL }).first();
  await call.focus();
  await page.keyboard.press("Enter");
  return { call, dialog: page.getByRole("dialog", { name: "Run 1 · logic, workhorse" }) };
}

for (const user of ["lena.brandt", "marcus.delaney"]) {
  for (const timeline of SCENES) {
    test(`business view (${user}, ${timeline}): no cost, no expand, no call trigger`, async ({
      page,
    }) => {
      const asked: string[] = [];
      page.on("request", (r) => {
        if (r.url().includes("/timeline/calls/")) asked.push(r.url());
      });
      await go(page, { timeline, user });
      await showAll(page);
      const panel = page.getByRole("tabpanel");
      await expect(panel.getByText(/\$|est\.|model cost|list prices/i)).toHaveCount(0);
      await expect(panel.locator("[aria-expanded]")).toHaveCount(0);
      await expect(panel.getByRole("button", { name: /view input and output/ })).toHaveCount(0);
      await expect(panel.getByRole("list", { name: /^Calls for/ })).toHaveCount(0);
      await expect(panel.locator("span[style*='left']")).toHaveCount(0); // no call bars
      // Every step still shows, with its time and outcome.
      await expect(panel.getByText(/^(PROTOLAB|LOGIQ) /).first()).toBeVisible();
      expect(asked).toEqual([]);
      await noAxeViolations(page);
    });
  }
}

test("relative times show where they change; every row's is still read", async ({ page }) => {
  await go(page, { timeline: "waits" });
  await showAll(page);
  const rows = await page.evaluate(() =>
    [...document.querySelectorAll('ol[aria-label="Events, newest first"] > li')].map((li) => {
      const time = li.querySelector("time");
      return {
        text: time?.textContent.trim() ?? "",
        hidden: time?.classList.contains("sr-only") ?? true,
        dateTime: time?.getAttribute("datetime") ?? "",
        title: time?.getAttribute("title") ?? "",
      };
    }),
  );
  expect(rows.length).toBeGreaterThan(5);
  rows.forEach((row, i) => {
    expect(row.text, `row ${String(i)} has a time for screen readers`).not.toBe("");
    expect(row.dateTime).not.toBe("");
    expect(row.title, "the exact time on hover").not.toBe("");
    const above = rows[i - 1];
    expect(row.hidden, `row ${String(i)} hides only a repeat`).toBe(
      above !== undefined && above.text === row.text,
    );
  });
  expect(rows.some((r) => r.hidden)).toBe(true); // the scene repeats a time
  // sr-only keeps it in the accessibility tree: the list's accessible text holds every row's.
  const read = await page.getByRole("list", { name: "Events, newest first" }).ariaSnapshot();
  for (const row of rows) expect(read).toContain(row.text);
});

test("an untimed step never draws a bar, even for an admin", async ({ page }) => {
  await go(page, { timeline: "waits" });
  await showAll(page);
  const untimed = page.getByRole("button", { name: /^PROTOLAB simulated( ·)? 27 minutes/ });
  await untimed.click();
  const item = page.locator("li", { has: untimed });
  await expect(item.locator("span[style*='left']")).toHaveCount(0);
  await expect(item.locator("span[style*='width']")).toHaveCount(0);
});

/** The dialog has finished opening: its box stops moving (it scales in). */
async function settled(page: Page) {
  const dialog = page.getByRole("dialog");
  let last = "";
  await expect
    .poll(async () => {
      const now = JSON.stringify(await dialog.boundingBox());
      const same = now === last;
      last = now;
      return same;
    })
    .toBe(true);
}

for (const width of [1440, 390]) {
  test(`call dialog at ${String(width)}: keyboard, trap both ways, Escape, focus back`, async ({
    page,
  }) => {
    await go(page, { timeline: "failed", width });
    const { call, dialog } = await openCall(page);
    await expect(dialog.getByRole("heading", { name: "What it returned" })).toBeVisible();
    for (let i = 0; i < 12; i++) {
      await page.keyboard.press("Tab");
      await expect(dialog.locator(":focus")).toHaveCount(1);
    }
    for (let i = 0; i < 12; i++) {
      await page.keyboard.press("Shift+Tab");
      await expect(dialog.locator(":focus")).toHaveCount(1);
    }
    await settled(page);
    await expect
      .poll(async () => (await dialog.boundingBox())?.width ?? Infinity)
      .toBeLessThanOrEqual(width);
    const overflows = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(overflows).toBe(false);
    await noAxeViolations(page);
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(call).toBeFocused();
  });
}

/** Long, realistic outputs: Run 1's logic for many systems, and an exploration's notes (an
 * outline, the only shape with nothing focusable inside). */
function longOutput(kind: "logic" | "explore") {
  const base = callDetail("c53-3");
  if (!base) throw new Error("no c53-3");
  if (kind === "logic") {
    const out = base.output as { ok: boolean; logic: { system: string }[] };
    const one = out.logic[0];
    if (!one) throw new Error("no logic");
    const logic = Array.from({ length: 40 }, (_, i) => ({ ...one, system: `sys-${String(i)}` }));
    return { ...base, output: { ...out, logic } };
  }
  const notes = Array.from({ length: 80 }, (_, i) => ({
    ref: `erp:accounts/pricing_rule.py#rule_${String(i)}`,
    changes: "likely",
    why: "It applies the discount before the commission basis is read.",
    lines: [i, i + 4],
  }));
  return {
    ...base,
    call: { ...base.call, agent: "LOGIQ", alias: "workhorse", purpose: "explore", run: null },
    simulation_id: null,
    output: { notes, questions: [] },
  };
}

async function longDialog(page: Page, kind: "logic" | "explore", width: number) {
  await go(page, { timeline: "failed", width });
  const body = longOutput(kind);
  await page.route("**/api/crs/*/timeline/calls/**", (route) => route.fulfill({ json: body }));
  const { dialog } = await openCall(page);
  await expect(dialog.getByRole("heading", { name: "What it returned" })).toBeVisible();
  await settled(page);
  return dialog;
}

for (const kind of ["logic", "explore"] as const) {
  for (const width of [1440, 390]) {
    test(`call dialog at ${String(width)}: a long ${kind} output scrolls inside the dialog`, async ({
      page,
    }) => {
      const dialog = await longDialog(page, kind, width);
      const fit = await dialog.evaluate((el) => {
        const r = el.getBoundingClientRect();
        const scrollers = [el, ...el.querySelectorAll("*")].filter((n) => {
          const s = getComputedStyle(n);
          return /(auto|scroll)/.test(s.overflowY) && n.scrollHeight > n.clientHeight + 1;
        });
        return {
          inView: r.top >= -1 && r.bottom <= window.innerHeight + 1,
          scrolls: scrollers.length > 0,
          wide: document.documentElement.scrollWidth > window.innerWidth,
        };
      });
      expect(fit.inView, "the dialog fits the viewport").toBe(true);
      expect(fit.scrolls, "its body scrolls, not the page").toBe(true);
      expect(fit.wide).toBe(false);
      if (kind === "logic") await noAxeViolations(page);
    });
  }
}

for (const width of [1440, 390]) {
  test(`call dialog at ${String(width)}: a long outline output has 0 axe violations`, async ({
    page,
  }) => {
    await longDialog(page, "explore", width);
    await noAxeViolations(page);
  });
}

test("call dialog: loading and failed states have 0 axe violations", async ({ page }) => {
  await go(page, { timeline: "failed", callFails: true });
  const { dialog } = await openCall(page);
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText(/didn't load|couldn't|try again/i).first()).toBeVisible();
  await noAxeViolations(page);
  await page.keyboard.press("Escape");
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await go(page, { timeline: "failed" });
  await page.route("**/api/crs/*/timeline/calls/**", () => {
    // never answers: the loading state stays
  });
  const held = await openCall(page);
  await expect(held.dialog).toBeVisible();
  await noAxeViolations(page);
});
