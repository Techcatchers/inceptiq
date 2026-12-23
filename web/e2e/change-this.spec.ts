// Request a change ("Change this" in the design), the CR loop's side (ADR 0015; the approved
// change-this design, screens 1 to 12), against mocked API routes typed from the schema
// (PRD 12 §9): Request a change on a signed CR opens
// Home prefilled and Send posts `follows`; intake's refusals show under the box; a CR without
// `can_change` has no button; the parent's four banners; a follow-up's lineage line and Impact's
// overlap card; the stale snapshot's stage, For you card and Run again's confirm, for the owner and a
// signer. Every new state with axe at 0 at 1440, 880 and 390, no overflow on the phone; SHOTS_DIR
// saves a full-page screenshot of each.
import { expect, test, type Page } from "@playwright/test";
import {
  ARCHIVED_FOLLOW_UP,
  FOLLOWS,
  OPEN_FOLLOW_UP,
  PREFILL,
  REPLACED_PART,
  REPLACED_WHOLE,
  SIGNED,
  SIGNED_STAGE,
  staleCard,
  staleStage,
  UNHELD_CARD,
  unheldStage,
} from "../test/change-this";
import { mockLineage, type Lineage } from "./fixtures/change-this";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const FINANCE = { id: "dep_finance", name: "Finance" };
const CAN_CHANGE: Lineage["cr"] = {
  stage: SIGNED_STAGE,
  can_change: true,
  change_prefill: PREFILL,
  auto_route_departments: [FINANCE],
};
const PARENT = (over: Lineage["cr"] = {}): Lineage["cr"] => ({ stage: SIGNED_STAGE, ...over });

/** create_cr's typed refusals (ADR 0015 §5): the server's `detail`, and the CR it points at. */
const notFollowable = (reason: string, detail: string, cr: string) => ({
  type: "not_followable",
  reason,
  detail,
  cr,
});
interface Shot {
  name: string;
  url: string;
  lineage: Lineage;
  ready: string | RegExp;
  act?: (page: Page) => Promise<void>;
}

const CHANGING = "/requests/?cr=CR-1042";
const SHOTS: Shot[] = [
  { name: "c01-parent", url: CHANGING, lineage: { cr: CAN_CHANGE }, ready: "Contract v2 signed" },
  {
    name: "c02-composer",
    url: "/?follows=CR-1042",
    lineage: { cr: CAN_CHANGE },
    ready: /This request changes/,
  },
  {
    name: "c03-composer-409",
    url: "/?follows=CR-1042",
    lineage: {
      cr: { ...CAN_CHANGE, followed_by: [OPEN_FOLLOW_UP] },
      create: {
        status: 409,
        problem: notFollowable("follow_up_open", "CR-1061 is already changing CR-1042", "CR-1061"),
      },
    },
    ready: /This request changes/,
    act: async (page) => {
      await page.getByRole("button", { name: "Send" }).click();
      await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toContainText(
        "CR-1061 is already changing CR-1042.",
      );
    },
  },
  {
    name: "c05-changing",
    url: CHANGING,
    lineage: { cr: PARENT({ followed_by: [OPEN_FOLLOW_UP] }) },
    ready: "Being changed in",
  },
  {
    name: "c06-changing-archived",
    url: CHANGING,
    lineage: { cr: PARENT({ followed_by: [ARCHIVED_FOLLOW_UP] }) },
    ready: /\(archived\)/,
  },
  {
    name: "c07-followup-impact",
    url: "/requests/?cr=CR-1061&tab=impact",
    lineage: { id: "CR-1061", cr: { follows: FOLLOWS, overlaps: 1 }, signed: [SIGNED] },
    ready: "Changes what CR-1042 signed",
  },
  {
    name: "c08-stale-owner",
    url: "/requests/?cr=CR-1058",
    lineage: {
      id: "CR-1058",
      cr: { stage: staleStage(true), stale_baselines: [FOLLOWS] },
      cards: [staleCard(true)],
    },
    ready: "usually takes 15 to 27 minutes",
  },
  {
    name: "c09-stale-signer",
    url: "/requests/?cr=CR-1058",
    lineage: {
      id: "CR-1058",
      user: "lena.brandt",
      cr: { stage: staleStage(false), stale_baselines: [FOLLOWS] },
      cards: [staleCard(false)],
    },
    ready: "Sofia Lindqvist runs PROTOLAB again to include its cases.",
  },
  {
    name: "c13-unheld-owner",
    url: "/requests/?cr=CR-1061",
    lineage: { id: "CR-1061", cr: { stage: unheldStage(true) }, cards: [UNHELD_CARD] },
    ready: "Run again is at the top of the page.",
  },
  {
    name: "c14-unheld-signer",
    url: "/requests/?cr=CR-1061",
    lineage: {
      id: "CR-1061",
      user: "lena.brandt",
      cr: { stage: unheldStage(false) },
      cards: [],
    },
    ready: "Waiting on Sofia Lindqvist to run the simulation again",
  },
  {
    name: "c10-stale-confirm",
    url: "/requests/?cr=CR-1058",
    lineage: {
      id: "CR-1058",
      cr: { stage: staleStage(true), stale_baselines: [FOLLOWS] },
      cards: [staleCard(true)],
    },
    ready: "usually takes 15 to 27 minutes",
    act: async (page) => {
      await page.getByRole("button", { name: "Run again" }).click();
      await expect(page.getByRole("group", { name: /Run PROTOLAB again/ })).toBeVisible();
    },
  },
  {
    name: "c11-replaced-part",
    url: CHANGING,
    lineage: { cr: { ...CAN_CHANGE, replaced: REPLACED_PART } },
    ready: "ERPNext replaced by",
  },
  {
    name: "c12-replaced-whole",
    url: CHANGING,
    lineage: { cr: PARENT({ replaced: REPLACED_WHOLE }) },
    ready: /To change this behaviour again, change CR-1061/,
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
      await page.goto(shot.url);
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

test("Request a change opens Home prefilled, and Send posts follows with the mentions", async ({
  page,
}) => {
  const served = await mockLineage(page, { cr: CAN_CHANGE });
  await page.goto(CHANGING);
  const bar = page.getByRole("group", { name: "Where CR-1042 is" });
  const change = bar.getByRole("link", { name: "Request a change" });
  await expect(change).toHaveAccessibleDescription(/Starts a new request that changes CR-1042/);
  await change.click();
  await expect(page).toHaveURL(/\/\?follows=CR-1042$/);
  const box = page.getByRole("textbox", { name: /Describe a change/ });
  await expect(box).toHaveValue(PREFILL.text);
  await expect(box).toBeFocused();
  await expect(box).toHaveAccessibleDescription(
    /This request changes CR-1042's contract v2, approved 2 days ago\. Rewrite it/,
  );
  await expect(page.getByText("Changes CR-1042 · contract v2", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove Finance" })).toBeVisible();
  await box.fill("Pay 10% instead of 8% on deals over $250,000.");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page).toHaveURL(/cr=CR-1061/);
  expect(served.created).toEqual([
    {
      text: "Pay 10% instead of 8% on deals over $250,000.",
      auto_route_departments: ["dep_finance"],
      auto_route_people: [],
      follows: "CR-1042",
    },
  ]);
});

test("Removing the link chip sends a plain request with the same text", async ({ page }) => {
  const served = await mockLineage(page, { cr: CAN_CHANGE });
  await page.goto("/?follows=CR-1042");
  await page.getByRole("button", { name: "Don't link this request to CR-1042" }).click();
  await expect(page.getByText(/This request changes/)).toHaveCount(0);
  const box = page.getByRole("textbox", { name: /Describe a change/ });
  await expect(box).toBeFocused();
  await expect(box).toHaveValue(PREFILL.text);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page).toHaveURL(/cr=CR-1061/);
  expect(served.created[0]?.follows).toBeUndefined();
});

const REFUSALS: {
  name: string;
  status: number;
  problem: Record<string, string>;
  text: string;
  link: string | null;
}[] = [
  {
    name: "a follow-up open",
    status: 409,
    problem: notFollowable("follow_up_open", "CR-1061 is already changing CR-1042", "CR-1061"),
    text: "CR-1061 is already changing CR-1042.",
    link: "Open CR-1061",
  },
  {
    name: "a follow-up archived",
    status: 409,
    problem: notFollowable(
      "follow_up_archived",
      "CR-1061 is changing CR-1042 (archived): unarchive it to carry on",
      "CR-1061",
    ),
    text: "CR-1061 is changing CR-1042 (archived): unarchive it to carry on.",
    link: "Open CR-1061",
  },
  {
    name: "not approved",
    status: 409,
    problem: notFollowable(
      "not_approved",
      "CR-1042 isn't approved for development yet: change it there",
      "CR-1042",
    ),
    text: "CR-1042 isn't approved for development yet: change it there.",
    link: "Open CR-1042",
  },
  {
    name: "replaced",
    status: 409,
    problem: notFollowable(
      "replaced",
      "CR-1042 was changed in CR-1061: change that instead",
      "CR-1061",
    ),
    text: "CR-1042 was changed in CR-1061: change that instead.",
    link: "Open CR-1061",
  },
  {
    name: "another project",
    status: 422,
    problem: { type: "unknown_parent", detail: "CR-1042 isn't one of this project's requests" },
    text: "CR-1042 isn't one of this project's requests.",
    link: null,
  },
];

for (const { name, status, problem, text, link } of REFUSALS)
  test(`Send refused (${name}): the server's words under the box, text kept`, async ({ page }) => {
    await mockLineage(page, { cr: CAN_CHANGE, create: { status, problem } });
    await page.goto("/?follows=CR-1042");
    await page.getByRole("button", { name: "Send" }).click();
    const alert = page.getByRole("alert").filter({ hasText: /\S/ });
    await expect(alert).toContainText(text);
    if (link) await expect(alert.getByRole("link", { name: link })).toBeVisible();
    await expect(page.getByText("The request wasn't created")).toHaveCount(0);
    await expect(page.getByRole("textbox", { name: /Describe a change/ })).toHaveValue(
      PREFILL.text,
    );
  });

test("An untyped 409 while linked (no connected system) stays Home's own send failure", async ({
  page,
}) => {
  await mockLineage(page, {
    cr: CAN_CHANGE,
    create: { status: 409, problem: { detail: "Connect a system to this project first" } },
  });
  await page.goto("/?follows=CR-1042");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("The request wasn't created")).toBeVisible();
  await expect(page.getByRole("link", { name: /^Open CR-/ })).toHaveCount(0);
});

test("No prefill: the box opens empty and says the request can't be changed now", async ({
  page,
}) => {
  await mockLineage(page, { cr: { stage: SIGNED_STAGE } });
  await page.goto("/?follows=CR-1042");
  await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toContainText(
    "CR-1042 can't be changed now",
  );
  await expect(page.getByRole("textbox", { name: /Describe a change/ })).toHaveValue("");
  await expect(page.getByText("Changes CR-1042 · contract v2")).toHaveCount(0);
});

test("A viewer without can_change sees no Request a change", async ({ page }) => {
  await mockLineage(page, { user: "marcus.delaney", cr: PARENT() });
  await page.goto(CHANGING);
  await expect(page.getByText("Contract v2 signed").first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Request a change" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Request a change" })).toHaveCount(0);
});

test("The four banners, one at a time, and none for a withdrawn follow-up", async ({ page }) => {
  const banner = page.getByRole("region", { name: "CR-1042's lineage" });
  const cases: [Lineage["cr"], RegExp][] = [
    [PARENT({ followed_by: [OPEN_FOLLOW_UP] }), /^Being changed in CR-1061, raised by you/],
    [
      PARENT({ followed_by: [ARCHIVED_FOLLOW_UP] }),
      /Being changed in CR-1061 \(archived\)\. You archived it/,
    ],
    [
      PARENT({ replaced: REPLACED_PART }),
      /^ERPNext replaced by CR-1061's contract v1.*IQ\sComp\sPlan is still checked against contract v2/,
    ],
    [
      PARENT({ replaced: REPLACED_WHOLE }),
      /^Replaced by CR-1061's contract v1.*ERPNext and IQ Comp Plan are checked against CR-1061's/,
    ],
  ];
  for (const [cr, words] of cases) {
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await mockLineage(page, { cr });
    await page.goto(CHANGING);
    await expect(banner).toHaveText(words);
    await expect(banner).toHaveCount(1);
  }
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await mockLineage(page, {
    cr: PARENT({ followed_by: [{ ...OPEN_FOLLOW_UP, status: "withdrawn", open: false }] }),
  });
  await page.goto(CHANGING);
  await expect(page.getByText("Contract v2 signed").first()).toBeVisible();
  await expect(banner).toHaveCount(0);
});

test("A follow-up's header names the contract it changes, on every tab", async ({ page }) => {
  await mockLineage(page, { id: "CR-1061", cr: { follows: FOLLOWS }, signed: [SIGNED] });
  for (const tab of ["foryou", "impact", "timeline"]) {
    await page.goto(`/requests/?cr=CR-1061&tab=${tab}`);
    const link = page.getByRole("link", { name: "CR-1042's contract v2" });
    await expect(link).toHaveAttribute(
      "href",
      /\/requests\/contract\/\?cr=CR-1042&tab=overview&v=2/,
    );
  }
});

test("Stale: the owner's Run again confirms in place, then re-runs PROTOLAB", async ({ page }) => {
  const served = await mockLineage(page, {
    id: "CR-1058",
    cr: { stage: staleStage(true), stale_baselines: [FOLLOWS] },
    cards: [staleCard(true)],
  });
  await page.goto("/requests/?cr=CR-1058");
  const bar = page.getByRole("group", { name: "Where CR-1058 is" });
  await expect(bar).toContainText("CR-1042 was approved since you simulated");
  await expect(
    page.getByRole("heading", { name: "CR-1042 was approved since you simulated" }),
  ).toBeVisible();
  await bar.getByRole("button", { name: "Run again" }).click();
  const confirm = bar.getByRole("group", { name: /Run PROTOLAB again/ });
  await expect(confirm).toHaveText(
    /Run PROTOLAB again\? It calls the models again and adds the scenarios CR-1042 signed\. These results stay until it finishes\./,
  );
  await expect(confirm.getByRole("button", { name: "Run again" })).toBeFocused();
  await confirm.getByRole("button", { name: "Keep these" }).click();
  await expect(bar.getByRole("button", { name: "Run again" })).toBeFocused();
  expect(served.posted).toEqual([]);
  await bar.getByRole("button", { name: "Run again" }).click();
  await bar
    .getByRole("group", { name: /Run PROTOLAB again/ })
    .getByRole("button", { name: "Run again" })
    .click();
  await expect.poll(() => served.posted).toEqual(["/simulation"]);
});

test("Stale: a signer waits on the owner, with no button", async ({ page }) => {
  await mockLineage(page, {
    id: "CR-1058",
    user: "lena.brandt",
    cr: { stage: staleStage(false), stale_baselines: [FOLLOWS] },
    cards: [staleCard(false)],
  });
  await page.goto("/requests/?cr=CR-1058");
  const bar = page.getByRole("group", { name: "Where CR-1058 is" });
  await expect(bar).toContainText("Waiting on Sofia Lindqvist to run PROTOLAB again");
  await expect(bar.getByRole("button", { name: "Run again" })).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: "CR-1042 was approved since this request was simulated" }),
  ).toBeVisible();
});

test("The overlap card's fixed column starts at one x, whatever a row says", async ({ page }) => {
  for (const size of WIDTHS) {
    await page.setViewportSize({ width: size.width, height: size.height });
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await mockLineage(page, { id: "CR-1061", cr: { follows: FOLLOWS }, signed: [SIGNED] });
    await page.goto("/requests/?cr=CR-1061&tab=impact");
    const cells = page.locator("[data-overlap-runs]");
    await expect(cells).toHaveCount(3);
    const boxes = await cells.evaluateAll((els) =>
      els.map((el) => {
        const r = el.getBoundingClientRect();
        return { x: Math.round(r.left), w: Math.round(r.width) };
      }),
    );
    const rows = await page
      .locator("[data-overlap-row] h3")
      .evaluateAll((els) => els.map((el) => Math.round(el.getBoundingClientRect().left)));
    expect(new Set(boxes.map((b) => b.x)).size, `fixed column at ${size.label}`).toBe(1);
    expect(new Set(boxes.map((b) => b.w)).size, `column width at ${size.label}`).toBe(1);
    expect(new Set(rows).size, `system names at ${size.label}`).toBe(1);
  }
});

test("The overlap card chips each system's roles in the signed contract", async ({ page }) => {
  await mockLineage(page, { id: "CR-1061", cr: { follows: FOLLOWS }, signed: [SIGNED] });
  await page.goto("/requests/?cr=CR-1061&tab=impact");
  const rows = page.locator("[data-overlap-row]");
  await expect(rows.nth(0)).toContainText("ERPNextChange target");
  await expect(rows.nth(1)).toContainText("IQ Comp PlanConsumer · must match");
  await expect(rows.nth(2)).toContainText("HubSpotData source");
  await expect(rows.nth(2)).not.toContainText("reads_something_new");
});
