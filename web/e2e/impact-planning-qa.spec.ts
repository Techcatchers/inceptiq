// QA for planning on Impact (ADR 0016 §7, as amended 25 Nov), against mocked API routes typed from
// the contract (PRD 12 §9): every view this change touches (planning only, code plus planning, code
// only, and an exploration from before the Linker) at 1440, 880 and 390 with axe at 0; a re-synced
// (stale) and a dropped (removed) model; "Not measured" never a 0 or a failure; no shift from
// loading to done on a planning-only project; and a planning area the Linker named where no model
// was chosen.
import { expect, test, type Page } from "@playwright/test";
import { impactOut, type ImpactView } from "../test/cr1042-impact";
import type { S } from "../test/fixtures";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const IMPACT = "/requests/?cr=CR-1042&tab=impact";
const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

type Edit = (o: S["ImpactOut"]) => S["ImpactOut"];

async function show(page: Page, view: ImpactView, edit: Edit = (o) => o) {
  await mockRequests(page, crWorld({ stage: "decided", impact: view }));
  await page.route("**/api/crs/*/impact", (route) =>
    route.fulfill({ contentType: "application/json", body: JSON.stringify(edit(impactOut(view))) }),
  );
  await page.goto(IMPACT);
}

/** Model 1 synced since, model 2's line items all gone (the graph no longer holds the model). */
const staleAndRemoved: Edit = (o) => ({
  ...o,
  planning: o.planning.map((m, i) =>
    i === 0
      ? { ...m, state: "stale", latest_version: "2026-11-24T09:00:00.000+0000" }
      : {
          ...m,
          state: "removed",
          items: [],
          touches: [],
          size: null,
          connection_id: null,
          system: null,
          latest_version: null,
        },
  ),
});

const MATRIX: { name: string; view: ImpactView; ready: string | RegExp; edit?: Edit }[] = [
  { name: "planning only", view: "planning", ready: "1 area likely changes." },
  { name: "code plus planning", view: "code_planning", ready: "3 areas likely change" },
  { name: "code only", view: "areas", ready: "3 areas likely change" },
  { name: "before the Linker", view: "done", ready: /Where the change lands|What it touches/ },
  {
    name: "stale and removed",
    view: "planning",
    ready: "no longer holds the line items",
    edit: staleAndRemoved,
  },
];

for (const shot of MATRIX) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: 0 axe violations, no sideways scroll`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await show(page, shot.view, shot.edit);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      await noAxeViolations(page);
      const over = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
      expect(over, `overflows at ${size.label}`).toBe(false);
    });
  }
}

test("code only and before the Linker: no planning card, the code-only boxes as before", async ({
  page,
}) => {
  for (const view of ["areas", "done"] as const) {
    await show(page, view);
    const panel = page.getByRole("tabpanel");
    await expect(panel.getByRole("heading", { level: 2 }).first()).toBeVisible();
    await expect(panel.getByText("Planning model", { exact: false })).toHaveCount(0);
    await expect(panel.getByText("Linked, with no line item chosen")).toHaveCount(0);
    await expect(panel.getByText("Not measured")).toHaveCount(0);
  }
});

test("stale says synced since; removed says so and shows no ledger", async ({ page }) => {
  await show(page, "planning", staleAndRemoved);
  const panel = page.getByRole("tabpanel");
  await expect(panel.getByText(", synced since")).toHaveCount(1);
  await expect(
    panel.getByText(/^The model no longer holds the line items LOGIQ chose/),
  ).toBeVisible();
  await expect(panel.getByText(/^Removed: the model no longer holds/)).toBeVisible(); // Models explored
  // One ledger left: the stale model's.
  await expect(panel.getByRole("heading", { name: "How much of a change", level: 3 })).toHaveCount(
    1,
  );
});

test("Not measured never reads as 0 or as failed", async ({ page }) => {
  await show(page, "planning");
  const rows = page.locator("[role=tabpanel] dl > div").filter({ hasText: "Not measured" });
  await expect(rows).toHaveCount(2);
  for (const row of await rows.all()) {
    const text = (await row.innerText()).replace(/\s+/g, " ");
    expect(text).toMatch(/not failed/);
    expect(text).not.toMatch(/\b0\b/);
    expect(text).not.toMatch(/\bfailed\b(?<!not failed)/i);
    const figure = row.locator("dd[data-figure]");
    if ((await figure.count()) > 0) expect((await figure.innerText()).trim()).toBe("");
  }
  // And no factor is shown red or as a failure anywhere in the models' cards.
  await expect(page.getByRole("tabpanel").getByText(/^Failed$/)).toHaveCount(0);
});

test("no shift: a planning-only project from loading through reading to done", async ({ page }) => {
  let held = true;
  let body: S["ImpactOut"] = impactOut("planning_reading");
  await mockRequests(page, crWorld({ stage: "decided", impact: "planning_reading" }));
  await page.route("**/api/crs/*/impact", async (route) => {
    if (held) return; // loading
    await route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });
  });
  const frame = () =>
    page.evaluate(() => {
      const box = (e: Element | null) => {
        const r = e?.getBoundingClientRect();
        return r ? [Math.round(r.left), Math.round(r.top), Math.round(r.width)] : null;
      };
      const cards = [...document.querySelectorAll("[role=tabpanel] .shadow-raised")];
      return { tabs: box(document.querySelector("[role=tablist]")), first: box(cards[0] ?? null) };
    });
  await page.goto(IMPACT);
  await expect(page.getByRole("tabpanel").locator(".skeleton").first()).toBeVisible();
  await expect(page.locator("h1")).toBeVisible();
  const loading = await frame();
  held = false;
  const firstTitles: string[] = [];
  for (const [view, ready] of [
    ["planning_reading", "is reading the line items"],
    ["planning", "1 area likely changes."],
  ] as const) {
    body = impactOut(view);
    await page.reload();
    await expect(page.getByText(ready).first()).toBeVisible();
    expect(await frame()).toEqual(loading);
    firstTitles.push(
      (await page.getByRole("tabpanel").getByRole("heading", { level: 2 }).first().textContent()) ??
        "",
    );
  }
  // The models' cards keep their place from reading to done.
  expect(new Set(firstTitles).size).toBe(1);
});

// D5 (fixed): a link whose planning search chose no line item (`plan.chosen_by: "none"`) leaves
// `planning` empty; its planning-only areas show in "Linked, with no line item chosen" all the same.
test("a planning area with no model chosen still shows on a code CR", async ({ page }) => {
  const LABEL = "Budget credit notes, planning only";
  await show(page, "areas", (o) => ({
    ...o,
    areas: [
      ...o.areas,
      {
        n: 9,
        label: LABEL,
        why: "The budget model nets credit notes.",
        state: "not_read",
        files: [],
        functions: [],
        kinds: ["planning"],
        line_items: [],
      },
    ],
    planning: [],
  }));
  await expect(page.getByText("3 areas likely change").first()).toBeVisible();
  await expect(page.getByText(LABEL)).toBeVisible();
});

// D2 (fixed): a planning-only project's run, before step 2b stores its link, gets `planning: []`
// and `systems: []`; `kinds_connected` says the project is planning only, so Impact shows the models'
// words from the start ("LOGIQ is linking your words to the models"), never code's, and the first
// card holds its place when the models' cards fill it. Its title moves from "What changes behind the
// scenes" to the first model's name, as no model is known before the link.
test("no shift and no code words: a planning-only run before its link is stored", async ({
  page,
}) => {
  const before: S["ImpactOut"] = {
    ...impactOut("planning_reading"),
    reading: "not_run",
    link: null,
    areas: [],
    planning: [],
  };
  let body = before;
  await mockRequests(page, crWorld({ stage: "decided", impact: "planning_reading" }));
  await page.route("**/api/crs/*/impact", (route) =>
    route.fulfill({ contentType: "application/json", body: JSON.stringify(body) }),
  );
  const firstBox = () =>
    page.evaluate(() => {
      const r = document.querySelector("[role=tabpanel] .shadow-raised")?.getBoundingClientRect();
      return r ? [Math.round(r.left), Math.round(r.top), Math.round(r.width)] : null;
    });
  const code = /the code|reads the functions|code connections only|No code system/;
  await page.goto(IMPACT);
  await expect(page.getByRole("tabpanel").getByRole("heading", { level: 2 }).first()).toBeVisible();
  const panel = page.getByRole("tabpanel");
  await expect(panel.getByText("LOGIQ is linking your words to the models")).toBeVisible();
  const first = await firstBox();
  const codeWords = await panel.getByText(code).count();
  body = impactOut("planning_reading");
  await page.reload();
  await expect(page.getByText("is reading the line items").first()).toBeVisible();
  expect(codeWords, "code-only words on a planning-only project").toBe(0);
  expect(await panel.getByText(code).count()).toBe(0);
  expect(await firstBox()).toEqual(first);
});
