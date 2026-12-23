// Long sandbox figures on Simulate's Scenarios (CR-1063, 24 Nov): the exact decimal strings a
// sandbox returns (28 significant digits, Python's `0E-26`) in a non-money unit, on CR-1061's
// two-run row (test/simulate-two-runs.ts) with its outputs swapped for them. Each row's Today and
// After figures stay inside their own cells and never meet, at 1440, 880 and 390, rounded, with the
// exact value on hover and focus; axe at 0. Then SIM-0048's shape: an intermediate decimal declared
// before the rounded int result, none differing, both shown and named. SHOTS_DIR saves the table.
import { expect, test, type Page } from "@playwright/test";
import { simulation, type SimWorld } from "../test/simulate-api";
import { CLOSE_CALL } from "../test/close-call";
import { approveWorld, mockApprove, simWorld } from "./fixtures/approve";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const URL = "/requests/?cr=CR-1061&tab=simulate";
const TAIL = "4933282548091068274123968";
type Outputs = Record<string, boolean | number | string | null> | null | undefined;

/** 406600 -> "406600.4933282548091068274123968"; a discount d -> "0.0<d>741858…"; 0 -> "0E-26". */
function long(outputs: Outputs): Outputs {
  if (!outputs) return outputs;
  const at = (k: string, v: unknown) => {
    if (typeof v !== "number") return v;
    if (v === 0) return "0E-26";
    return k === "discount_cents" ? `0.0${String(v)}74185835055371152323` : `${String(v)}.${TAIL}`;
  };
  return Object.fromEntries(Object.entries(outputs).map(([k, v]) => [k, at(k, v)])) as Outputs;
}

function longSim(w: SimWorld) {
  const sim = simulation(w);
  return {
    ...sim,
    outputs: sim.outputs.map((o) => ({ ...o, type: "decimal" as const, unit: "units" })),
    cells: sim.cells.map((c) => ({
      ...c,
      as_is: long(c.as_is),
      to_be: long(c.to_be),
      dissent: c.dissent?.map((d) => ({ ...d, as_is: long(d.as_is), to_be: long(d.to_be) })),
    })),
  };
}

/** SIM-0048's shape: `std_dev_demand_during_lt` (a decimal, an intermediate), then
 * `safety_stock_units` (an int the code already rounded), the same on both runs. */
function stockSim(w: SimWorld) {
  const sim = simulation(w);
  const out = (o: Outputs) => {
    const net = Number(o?.net_total_cents ?? 0);
    return { std_dev_demand_during_lt: `${String(net)}.${TAIL}`, safety_stock_units: net / 100 };
  };
  return {
    ...sim,
    outputs: [
      { name: "std_dev_demand_during_lt", type: "decimal" as const, unit: "units" },
      { name: "safety_stock_units", type: "int" as const, unit: "units" },
    ],
    cells: sim.cells.map((c) => ({
      ...c,
      differs: [],
      dissent: c.dissent?.map((d) => ({ ...d, as_is: null, to_be: out(d.to_be) })),
      as_is: { std_dev_demand_during_lt: "0E-26", safety_stock_units: 0 },
      to_be: out(c.to_be),
    })),
  };
}

const VARIANTS = { long: longSim, stock: stockSim };

async function open(page: Page, variant: keyof typeof VARIANTS = "long") {
  const w = simWorld({ twoRun: "ok" });
  await mockApprove(page, w, approveWorld());
  // Registered last, so it's asked first: the simulation with long figures, by ID or not.
  const body = JSON.stringify(VARIANTS[variant](w));
  await page.route("**/api/crs/CR-1061/simulation**", (route) =>
    route.fulfill({ contentType: "application/json", body }),
  );
  await page.goto(URL);
  const table = page.getByRole("table", { name: /^Scenarios, with today and after/ });
  await expect(table).toBeVisible();
  return table;
}

/** Each row's Today and After figure text as drawn (a Range over each visible text node, so overflow
 * counts; screen-reader-only text is left out), with its own cell's box. */
async function boxes(page: Page) {
  return page.evaluate(() => {
    const rect = (el: Element) => {
      const box = { left: Infinity, right: -Infinity, top: Infinity, bottom: -Infinity };
      const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      for (let n = walk.nextNode(); n; n = walk.nextNode()) {
        if (n.parentElement?.closest(".sr-only") || !n.textContent?.trim()) continue;
        const r = document.createRange();
        r.selectNodeContents(n);
        const b = r.getBoundingClientRect();
        box.left = Math.min(box.left, b.left);
        box.right = Math.max(box.right, b.right);
        box.top = Math.min(box.top, b.top);
        box.bottom = Math.max(box.bottom, b.bottom);
      }
      return box;
    };
    const table = [...document.querySelectorAll("table")].find((t) =>
      t.querySelector("caption")?.textContent.startsWith("Scenarios, with today"),
    );
    return [...(table?.querySelectorAll("tbody tr") ?? [])].flatMap((tr) => {
      const today = tr.querySelector('td[data-label="Today"]');
      const after = tr.querySelector('td[data-label="After"]');
      if (!today || !after) return [];
      return [
        {
          today: rect(today),
          todayCell: today.getBoundingClientRect().toJSON() as DOMRect,
          after: rect(after),
          afterCell: after.getBoundingClientRect().toJSON() as DOMRect,
        },
      ];
    });
  });
}

const SIZES = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

for (const [variant, size] of (["long", "stock"] as const).flatMap((v) =>
  SIZES.map((z) => [v, z] as const),
)) {
  test(`${variant} figures at ${size.label}: Today and After never meet, each inside its cell`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    const table = await open(page, variant);
    const dir = process.env.SHOTS_DIR;
    if (dir) {
      // The full page at the top, clipped to the table: the sticky section bar stays above it.
      const box = await table.evaluate((t) => {
        const r = t.getBoundingClientRect();
        return { x: r.x, y: r.y + window.scrollY, width: r.width, height: r.height };
      });
      await page.evaluate(() => {
        window.scrollTo(0, 0);
      });
      const clip = { ...box, x: Math.max(0, box.x - 8), width: box.width + 16 };
      await page.screenshot({
        path: `${dir}/scenarios-${variant}-${size.label}.png`,
        fullPage: true,
        clip,
      });
    }
    const rows = await boxes(page);
    expect(rows.length).toBeGreaterThan(0);
    const slack = 0.5; // sub-pixel rounding
    for (const r of rows) {
      expect(r.today.right).toBeLessThanOrEqual(r.todayCell.right + slack);
      expect(r.today.left).toBeGreaterThanOrEqual(r.todayCell.left - slack);
      expect(r.after.right).toBeLessThanOrEqual(r.afterCell.right + slack);
      expect(r.after.left).toBeGreaterThanOrEqual(r.afterCell.left - slack);
      const apart =
        r.today.right <= r.after.left + slack ||
        r.today.bottom <= r.after.top + slack ||
        r.after.bottom <= r.today.top + slack;
      expect(apart, "Today's and After's figures intersect").toBe(true);
    }
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth),
    ).toBe(false);
  });
}

test("long figures read rounded, the exact value on hover and to screen readers, no tab stop", async ({
  page,
}) => {
  const table = await open(page);
  // What's drawn: screen-reader-only text (", exactly …") left out.
  const drawn = await table.evaluate((t) => {
    const copy = t.cloneNode(true) as HTMLElement;
    copy.querySelectorAll(".sr-only").forEach((n) => {
      n.remove();
    });
    return copy.textContent;
  });
  expect(drawn).not.toContain(TAIL);
  expect(drawn).toContain("406,600.49 units");
  const figure = table.getByText("406,600.49 units").first();
  await expect(figure).toHaveText(`406,600.49 units, exactly 406,600.${TAIL} units`);
  // React Aria opens a tooltip on hover only once the pointer is the modality: a click first.
  await table.getByRole("columnheader", { name: "Scenario" }).click();
  await figure.hover();
  await expect(page.getByRole("tooltip")).toHaveText(`406,600.${TAIL} unitsExact value`);
  // Read once: the tooltip's digits are hidden from screen readers (the figure's own text has them);
  // its name is "Exact value".
  await expect(page.getByRole("tooltip").locator('[aria-hidden="true"]')).toHaveText(
    `406,600.${TAIL} units`,
  );
  await expect(page.getByRole("tooltip")).toHaveAccessibleName("Exact value");
  const dir = process.env.SHOTS_DIR;
  if (dir) {
    await expect(page.getByRole("tooltip")).toHaveCSS("opacity", "1"); // its fade-in done
    await page.screenshot({ path: `${dir}/exact-on-hover-1440.png` });
  }
  await page.mouse.move(0, 0);
  await expect(page.getByRole("tooltip")).toBeHidden();
  // Never a tab stop: no figure in the tab order.
  expect(await table.locator("[tabindex='0']").filter({ hasText: ", exactly" }).count()).toBe(0);
  await noAxeViolations(page);
});

test("an intermediate and its rounded result: both shown on every row, named, in order", async ({
  page,
}) => {
  const table = await open(page, "stock");
  const row = table.getByRole("row").filter({ hasText: "S1 · Repeat customer" });
  const after = row.locator('td[data-label="After"]');
  await expect(after).toContainText("Std dev demand during lt 406,600.49 units");
  await expect(after).toContainText("Safety stock units 4066 units");
  const today = row.locator('td[data-label="Today"]');
  await expect(today).toContainText("Std dev demand during lt 0 units");
  await expect(today).toContainText("Safety stock units 0 units");
  await expect(table).not.toContainText("0E-26");
  // An unchanged row still shows the result, not the intermediate alone.
  const s2 = table.getByRole("row").filter({ hasText: "S2 · First order" });
  await expect(s2.locator('td[data-label="After"]')).toContainText("Safety stock units 1960 units");
  await noAxeViolations(page);
});

const OTHER = "791.4911111111111111111111111";

test("Show runs on a k = 3 row: runs that round alike read their exact values", async ({
  page,
}) => {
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
      as_is: at(c.as_is, `791.${TAIL}`),
      to_be: at(c.to_be, `791.${TAIL}`),
      dissent: c.dissent?.map((d) => ({ ...d, to_be: at(d.to_be, OTHER) })),
    })),
  });
  await page.route("**/api/crs/CR-1061/simulation**", (route) =>
    route.fulfill({ contentType: "application/json", body }),
  );
  await page.goto(URL);
  await page.getByRole("button", { name: "Show runs for S7" }).click();
  const runs = page.getByRole("region", { name: "S7: each run's figure" });
  await expect(runs).toContainText(`791.${TAIL} units`);
  await expect(runs).toContainText(`${OTHER} units`);
  await noAxeViolations(page);
  const dir = process.env.SHOTS_DIR;
  if (dir) {
    const row = page.getByRole("row").filter({ hasText: "S7 · Large order" }).first();
    await row.scrollIntoViewIfNeeded();
    const top = await row.boundingBox();
    const bottom = await runs.boundingBox();
    if (top && bottom)
      await page.screenshot({
        path: `${dir}/show-runs-near-1440.png`,
        clip: { x: 0, y: top.y, width: 1440, height: bottom.y + bottom.height - top.y + 16 },
      });
  }
});

test("a close call's two readings that round alike read their exact values", async ({ page }) => {
  const near = (o: (typeof CLOSE_CALL.options)[number], v: string) =>
    o.priced && {
      ...o,
      priced: {
        ...o.priced,
        figure: v,
        unit: "units",
        cases: o.priced.cases.map((c) => ({ ...c, figure: v, unit: "units" })),
      },
    };
  const [one, two] = CLOSE_CALL.options;
  if (!one || !two) throw new Error("no options");
  const question = { ...CLOSE_CALL, options: [near(one, `791.${TAIL}`), near(two, OTHER)] };
  await mockRequests(page, crWorld({ stage: "awaiting" }));
  await page.route("**/api/crs/CR-1042/for-you", (route) =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        acting_as: "requirement owner",
        cards: [{ kind: "question", question }],
      }),
    }),
  );
  await page.goto("/requests/?cr=CR-1042");
  const options = page.getByRole("radiogroup");
  await expect(options).toContainText(`Payout 791.${TAIL} units on\u00a0S3`);
  await expect(options).toContainText(`Payout ${OTHER} units on\u00a0S3`);
  await noAxeViolations(page);
  const dir = process.env.SHOTS_DIR;
  if (dir) await options.screenshot({ path: `${dir}/close-call-options-near-1440.png` });
});
