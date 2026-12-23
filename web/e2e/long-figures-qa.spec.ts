// QA for CR-1063's long figures: five declared outputs with none differing at 390, the
// keyboard path to a rounded figure's exact value (its text and Show runs, never a tab stop), axe on
// the Contract's Scenarios table with long figures, and Show runs with runs that round alike. Mocked
// API routes on the worktree's own `next dev` (E2E_BASE_URL).
import { expect, test, type Page } from "@playwright/test";
import { contractReply, contractWorld } from "../test/contract-api";
import { simulation } from "../test/simulate-api";
import { approveWorld, mockApprove, simWorld } from "./fixtures/approve";
import { mockContract } from "./fixtures/contract";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const TAIL = "4933282548091068274123968";
type Outputs = Record<string, boolean | number | string | null> | null | undefined;

/** Every number a long decimal: 406600 -> "406600.4933…". */
const long = (o: Outputs): Outputs =>
  o &&
  Object.fromEntries(
    Object.entries(o).map(([k, v]) => [k, typeof v === "number" ? `${String(v)}.${TAIL}` : v]),
  );

const FIVE = [
  "opening_stock",
  "demand_during_lt",
  "std_dev_demand",
  "safety_stock",
  "reorder_point",
];

/** CR-1061's two-run simulation with five declared decimal outputs, none differing. */
function fiveSim() {
  const sim = simulation(simWorld({ twoRun: "ok" }));
  const five = (o: Outputs): Outputs => {
    if (!o) return o;
    const net = Number(o.net_total_cents ?? 0);
    return Object.fromEntries(FIVE.map((n, i) => [n, `${String(net * (i + 1))}.${TAIL}`]));
  };
  return {
    ...sim,
    outputs: FIVE.map((name) => ({ name, type: "decimal" as const, unit: "units" })),
    cells: sim.cells.map((c) => ({
      ...c,
      differs: [],
      as_is: five(c.as_is),
      to_be: five(c.to_be),
      dissent: c.dissent?.map((d) => ({ ...d, as_is: five(d.as_is), to_be: five(d.to_be) })),
    })),
  };
}

async function openSimulate(page: Page) {
  const w = simWorld({ twoRun: "ok" });
  await mockApprove(page, w, approveWorld());
  const body = JSON.stringify(fiveSim());
  await page.route("**/api/crs/CR-1061/simulation**", (route) =>
    route.fulfill({ contentType: "application/json", body }),
  );
  await page.goto("/requests/?cr=CR-1061&tab=simulate");
  const table = page.getByRole("table", { name: /^Scenarios, with today and after/ });
  await expect(table).toBeVisible();
  return table;
}

test("five outputs, none differing, at 390: each named, nothing overlaps or scrolls sideways", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const table = await openSimulate(page);
  const row = table.getByRole("row").filter({ hasText: "S1 · Repeat customer" });
  const after = row.locator('td[data-label="After"]');
  for (const label of [
    "Opening stock",
    "Demand during lt",
    "Std dev demand",
    "Safety stock",
    "Reorder point",
  ])
    await expect(after).toContainText(label);
  await expect(row.locator('td[data-label="Today"]')).toContainText("Reorder point");
  // Every figure line inside its own cell, and no two lines of different cells overlapping.
  const overlaps = await page.evaluate(() => {
    const table = [...document.querySelectorAll("table")].find((t) =>
      t.querySelector("caption")?.textContent.startsWith("Scenarios, with today"),
    );
    const bad: string[] = [];
    for (const td of table?.querySelectorAll("tbody td") ?? []) {
      const cell = td.getBoundingClientRect();
      for (const line of td.querySelectorAll(":scope > span")) {
        const r = line.getBoundingClientRect();
        if (r.left < cell.left - 0.5 || r.right > cell.right + 0.5)
          bad.push(`${td.getAttribute("data-label") ?? "?"}: ${line.textContent.slice(0, 40)}`);
      }
    }
    return bad;
  });
  expect(overlaps).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(
    false,
  );
  await noAxeViolations(page);
});

// Changed with the review: a rounded figure is never a tab
// stop (a page reached 178). Its exact value is in its screen-reader text, the tooltip is for a
// pointer and hidden from screen readers, and the keyboard reaches every exact value in Show runs.
test("keyboard only: no rounded figure is a tab stop, and each carries its exact value as text", async ({
  page,
}) => {
  const table = await openSimulate(page);
  await page.locator("body").click({ position: { x: 1, y: 1 } }); // start of the tab order
  for (let i = 0; i < 60; i++) {
    await page.keyboard.press("Tab");
    // The page itself (where Tab wraps) holds every figure: only a stop inside it counts.
    const onFigure = await page.evaluate(() => {
      const a = document.activeElement;
      return !!a && a !== document.body && a.textContent.includes(", exactly");
    });
    expect(onFigure, "a rounded figure took a tab stop").toBe(false);
  }
  const figure = table
    .locator("span[translate='no']")
    .filter({ hasText: /, exactly / })
    .first();
  await expect(figure).toHaveText(/^[\d,.]+ units, exactly [\d,.]+ units$/);
  expect(await figure.textContent()).toContain(TAIL);
  await page.getByRole("button", { name: "Show runs for S1", exact: true }).click();
  await expect(page.getByRole("region", { name: "S1: each run's figure" })).toContainText(TAIL);
});

test("the Contract's Scenarios table with long figures: rounded, exact on hover, axe at 0", async ({
  page,
}) => {
  const w = contractWorld({});
  await mockContract(page, w);
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const reply = contractReply(w, {
      method: request.method(),
      path: new URL(request.url()).pathname,
      body: request.postDataJSON() as unknown,
    });
    if (!reply) return route.fallback();
    const body = reply.body as Record<string, unknown>;
    const outputs = (body.outputs as { name: string }[] | undefined)?.map((o) => ({
      ...o,
      unit: "units",
    }));
    const outcomes = (body.outcomes as { outputs: Outputs }[] | undefined)?.map((o) => ({
      ...o,
      outputs: long(o.outputs),
    }));
    const cells = (body.cells as { as_is: Outputs; to_be: Outputs }[] | undefined)?.map((c) => ({
      ...c,
      as_is: long(c.as_is),
      to_be: long(c.to_be),
    }));
    const changed = {
      ...body,
      ...(outputs && { outputs }),
      ...(outcomes && { outcomes }),
      ...(cells && { cells }),
    };
    return route.fulfill({
      status: reply.status,
      contentType: "application/json",
      body: JSON.stringify(changed),
    });
  });
  await page.goto("/requests/contract/?cr=CR-1061&tab=scenarios");
  await expect(page.getByText("Left out of the contract")).toBeVisible();
  const drawn = await page.evaluate(() => {
    const copy = document.body.cloneNode(true) as HTMLElement;
    copy.querySelectorAll(".sr-only").forEach((n) => {
      n.remove();
    });
    return copy.textContent;
  });
  const figure = page.locator("td span[tabindex='-1']").filter({ hasText: ", exactly" }).first();
  await expect(figure).toBeVisible();
  // React Aria opens a tooltip on hover once the pointer is the modality: a click first.
  await page.getByRole("columnheader").first().click();
  await figure.hover();
  await expect(page.getByRole("tooltip")).toContainText(TAIL);
  await noAxeViolations(page);
  // Recorded for the report: whether the Left out card draws the long figures in full.
  test.info().annotations.push({
    type: "left-out-raw-tail",
    description: String(drawn.includes(TAIL)),
  });
});

// Defect QA-1 (major), fixed: Show runs' table on a k = 3 row drew each run's figure rounded, with
// no exact value, and marked a difference from Run 1 by the rounded text: Run 3's dissent, 791.4911…
// against 791.4933…, read "791.49 units" like the others, not underlined, under "2/3 agree".
test("Show runs tells a dissenting run apart when the figures round alike", async ({ page }) => {
  const w = simWorld({});
  await mockApprove(page, w, approveWorld());
  const sim = simulation(w);
  const at = (o: Outputs, v: string): Outputs =>
    o && Object.fromEntries(Object.keys(o).map((k) => [k, v]));
  const body = JSON.stringify({
    ...sim,
    outputs: sim.outputs.map((o) => ({ ...o, type: "decimal", unit: "units" })),
    cells: sim.cells.map((c) => ({
      ...c,
      as_is: at(c.as_is, "791.4933282548091068274123968"),
      to_be: at(c.to_be, "791.4933282548091068274123968"),
      dissent: c.dissent?.map((d) => ({ ...d, to_be: at(d.to_be, "791.4911111111111111") })),
    })),
  });
  await page.route("**/api/crs/CR-1061/simulation**", (route) =>
    route.fulfill({ contentType: "application/json", body }),
  );
  await page.goto("/requests/?cr=CR-1061&tab=simulate");
  await page.getByRole("button", { name: "Show runs for S7" }).click();
  const runs = page.getByRole("table", { name: /S7: Net total after the change/ });
  const row = runs.getByRole("row", { name: /IQ Revenue Plan/ });
  const cells = row.getByRole("cell");
  await expect(cells).toHaveCount(3);
  const texts = await cells.allTextContents();
  expect(new Set(texts).size, `each run's figure as drawn: ${texts.join(" | ")}`).toBeGreaterThan(
    1,
  );
});
