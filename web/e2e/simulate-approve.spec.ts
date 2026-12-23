// The CR page's Simulate tab on a CR with no seeded examples (CR-1061): the generic tab, with the
// approve card last (the generic-simulate design; ADR 0012 §8.2), against mocked API routes
// typed from the schema (PRD 12 §9). Each approve state with axe at 0 violations at 1440, 880 and 390 and
// no overflow on the phone; then Approve by keyboard: the body pins the simulation, and focus moves to
// the result, which links to the Contract page. SHOTS_DIR saves a full-page screenshot of each state.
import { expect, test, type Page } from "@playwright/test";
import {
  approveWorld,
  mockApprove,
  simWorld,
  type ApproveWorld,
  type SimWorld,
} from "./fixtures/approve";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const URL = "/requests/?cr=CR-1061&tab=simulate";

interface Shot {
  name: string;
  sim?: Partial<SimWorld>;
  approve?: Partial<ApproveWorld>;
  ready: string;
  act?: (page: Page) => Promise<void>;
}

const approveIt = async (page: Page) => {
  await page.getByRole("button", { name: "Approve the behaviour" }).click();
  await expect(page.getByRole("link", { name: "Open the contract" })).toBeVisible();
};

const SHOTS: Shot[] = [
  { name: "approve-ready", ready: "Approving pins it to SIM-0007" },
  { name: "approve-waits-d1", sim: { state: "disagree" }, ready: "Approve waits for D1." },
  { name: "approve-drafting", sim: { state: "running" }, ready: "PROTOLAB is still simulating." },
  {
    name: "approve-onlooker",
    sim: { user: "lena.brandt" },
    ready: "Sofia Lindqvist approves the behaviour",
  },
  { name: "approve-done", ready: "Approving pins it to SIM-0007", act: approveIt },
  {
    name: "approve-no-signers",
    approve: { noSigners: true },
    ready: "Approving pins it to SIM-0007",
    act: approveIt,
  },
  {
    name: "approve-refused",
    approve: {
      refuse: { status: 409, body: { detail: "The behaviour changed: review it again" } },
    },
    ready: "Approving pins it to SIM-0007",
    act: async (page) => {
      await page.getByRole("button", { name: "Approve the behaviour" }).click();
      await expect(page.getByText("Not approved")).toBeVisible();
    },
  },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockApprove(page, simWorld(shot.sim), approveWorld(shot.approve));
      await page.goto(URL);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.act) await shot.act(page);
      await noAxeViolations(page);
      if (size.width < 400) {
        const overflows = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(overflows, `overflows horizontally at ${size.label}`).toBe(false);
      }
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

test("a generic CR never asks for the engine's behaviour", async ({ page }) => {
  const a = approveWorld();
  await mockApprove(page, simWorld(), a);
  await page.goto(URL);
  await expect(page.getByRole("heading", { name: /^PROTOLAB ran 3 times/ })).toBeVisible();
  await expect(page.getByText("No readings yet")).toBeHidden();
  expect(a.behaviourReads).toBe(0);
});

test("Approve by keyboard pins the simulation, and focus moves to the result", async ({ page }) => {
  const a = approveWorld();
  await mockApprove(page, simWorld(), a);
  await page.goto(URL);
  const approve = page.getByRole("button", { name: "Approve the behaviour" });
  // The body's button is the one control by that name: the stage bar's link here says it jumps.
  await expect(approve).toHaveCount(1);
  await expect(page.getByRole("link", { name: "Approve the behaviour" })).toHaveCount(0);
  await approve.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "You approved the behaviour" })).toBeFocused();
  expect(a.approvals).toEqual([
    { fingerprint: "4be07d2c9a11f0e83d5b27c46e90a1f2", simulation_id: "SIM-0007" },
  ]);
  await expect(page.getByText(/PACTIQ built contract v1 from SIM-0007\./)).toBeVisible();
  await expect(page.getByRole("link", { name: "Open the contract" })).toHaveAttribute(
    "href",
    "/requests/contract/?cr=CR-1061&tab=overview",
  );
  await noAxeViolations(page);
});
