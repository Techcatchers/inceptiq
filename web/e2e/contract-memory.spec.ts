// Signed contracts as knowledge (ADR 0015; the approved change-this design, screens 13 to
// 21), against mocked API routes typed from the schema (PRD 12 §9): CR-1061's Simulate tab with the
// cases CR-1042's contract v2 signed, the stale Approve and its 409, and the Contract page's signer
// reasons, "Changes CR-1042's contract v2", the sign-off hold and a replaced system. Every state with
// axe at 0 violations at 1440, 880 and 390 and no overflow on the phone, then the flows. SHOTS_DIR
// saves a full-page screenshot of each state.
import { expect, test, type Page } from "@playwright/test";
import {
  approveWorld,
  mockApprove,
  simWorld,
  type ApproveWorld,
  type SimWorld,
} from "./fixtures/approve";
import { contractWorld, mockContract, type ContractWorld } from "./fixtures/contract";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const SIMULATE = "/requests/?cr=CR-1061&tab=simulate";
const CONTRACT = "/requests/contract/?cr=CR-1061";

interface Shot {
  name: string;
  url: string;
  sim?: Partial<SimWorld>;
  approve?: Partial<ApproveWorld>;
  contract?: Partial<ContractWorld>;
  ready: string;
  act?: (page: Page) => Promise<void>;
}

const SHOTS: Shot[] = [
  {
    name: "m13-inherited",
    url: SIMULATE,
    sim: { inherited: "mixed" },
    ready: "From CR-1042's contract v2",
  },
  {
    name: "m13-left-only",
    url: SIMULATE,
    sim: { inherited: "left-only" },
    ready: "From CR-1042's contract",
  },
  { name: "m14-stale", url: SIMULATE, sim: { stale: true }, ready: "Approve waits for Run again" },
  {
    name: "m15-stale-409",
    url: SIMULATE,
    approve: { staleRace: true },
    ready: "Approving pins it to SIM-0007",
    act: async (page) => {
      await page.getByRole("button", { name: "Approve the behaviour" }).click();
      await expect(
        page.getByRole("alert").filter({ hasText: "CR-1058 was approved" }),
      ).toBeVisible();
    },
  },
  {
    name: "m16-follows",
    url: CONTRACT,
    contract: { memory: "follows" },
    ready: "Changes CR-1042's contract v2",
  },
  {
    name: "m17-same",
    url: CONTRACT,
    contract: { memory: "same" },
    ready: "nothing they signed changes",
  },
  {
    name: "m18-hold",
    url: CONTRACT,
    contract: { memory: "held", user: "sofia.lindqvist", canRerun: true },
    ready: "CR-1058 was approved since you simulated",
  },
  {
    name: "m19-hold-confirm",
    url: CONTRACT,
    contract: { memory: "held", user: "sofia.lindqvist", canRerun: true },
    ready: "CR-1058 was approved since you simulated",
    act: async (page) => {
      await page.getByRole("button", { name: "Run again" }).click();
      await expect(page.getByRole("group", { name: /^Run PROTOLAB again\?/ })).toBeVisible();
    },
  },
  {
    name: "m19-hold-signer",
    url: CONTRACT,
    contract: { memory: "held", user: "kenji.watanabe" },
    ready: "runs PROTOLAB again",
  },
  {
    name: "m21-replaced",
    url: `${CONTRACT}&tab=conformance&cell=S1.erp`,
    contract: { memory: "replaced", state: "signed", user: "kenji.watanabe" },
    ready: "Not checked here · replaced",
  },
  {
    name: "m21-replaced-overview",
    url: CONTRACT,
    contract: { memory: "replaced", state: "signed", user: "kenji.watanabe" },
    ready: "Replaced by CR-1072's contract v1",
  },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

async function mock(page: Page, shot: Pick<Shot, "sim" | "approve" | "contract">) {
  if (shot.contract) await mockContract(page, contractWorld(shot.contract));
  else await mockApprove(page, simWorld(shot.sim), approveWorld(shot.approve));
}

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mock(page, shot);
      await page.goto(shot.url);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.act) await shot.act(page);
      await noAxeViolations(page);
      if (size.width < 400) {
        const overflows = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(overflows, `${shot.name} overflows horizontally at 390`).toBe(false);
      }
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

test("the amber row is named by its words, and the inherited table's columns share their edges", async ({
  page,
}) => {
  await mock(page, { sim: { inherited: "mixed" } });
  await page.goto(SIMULATE);
  const table = page.getByRole("table", { name: /^Scenarios from CR-1042's contract v2/ });
  const amber = table.getByText("Changed · not explained by this request's decisions");
  await expect(amber).toBeVisible();
  await expect(amber.locator("xpath=ancestor::tr")).toContainText(
    "I-04 · An invoice split across two lines",
  );
  // Every row's cells start at the same x, column by column (the left-out rows span the last three).
  const lefts = await table
    .locator("tbody tr:not(:first-child)")
    .evaluateAll((rows) =>
      rows.map((r) => [...r.children].map((c) => Math.round(c.getBoundingClientRect().left))),
    );
  const full = lefts.filter((l) => l.length === 4);
  for (const l of full) expect(l).toEqual(full[0]);
  for (const l of lefts.filter((x) => x.length === 2)) expect(l).toEqual(full[0]?.slice(0, 2));
});

test("See them moves focus to the inherited card", async ({ page }) => {
  await mock(page, { sim: { inherited: "mixed" } });
  await page.goto(SIMULATE);
  await page
    .getByRole("button", { name: "See the cases from CR-1042's contract v2" })
    .first()
    .click();
  await expect(page.getByRole("heading", { name: "From CR-1042's contract v2" })).toBeFocused();
});

test("Approve stays disabled while stale, described by why", async ({ page }) => {
  await mock(page, { sim: { stale: true } });
  await page.goto(SIMULATE);
  const approve = page.getByRole("button", { name: "Approve the behaviour" }).last();
  await expect(approve).toBeDisabled();
  await expect(approve).toHaveAccessibleDescription("Approve waits for Run again");
});

test("the hold's Run again confirms in place: Keep waiting returns focus, Run again posts", async ({
  page,
}) => {
  const world = contractWorld({ memory: "held", user: "sofia.lindqvist", canRerun: true });
  await mockContract(page, world);
  await page.goto(CONTRACT);
  const trigger = page.getByRole("button", { name: "Run again" });
  await trigger.click();
  const confirm = page.getByRole("group", { name: /^Run PROTOLAB again\?/ });
  await expect(confirm.getByRole("button", { name: "Run again" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await trigger.click();
  await confirm.getByRole("button", { name: "Run again" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Running PROTOLAB again" }),
  ).toBeAttached();
  expect(world.reruns).toBe(1);
});

test("Show them opens the scenarios that stay the same, in place", async ({ page }) => {
  await mockContract(page, contractWorld({ memory: "follows" }));
  await page.goto(CONTRACT);
  const more = page.getByRole("button", { name: "Show them" });
  await expect(more).toHaveAttribute("aria-expanded", "false");
  await more.click();
  await expect(page.getByText(/^I-01 · /)).toBeVisible();
  await expect(page.getByRole("button", { name: "Hide the same" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
});
