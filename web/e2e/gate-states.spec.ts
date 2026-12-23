// The states PRD 12 §13's gates found unshot, each at
// 1440, 880 and 390 with axe at 0 and no sideways scroll, against mocked API routes (PRD 12 §9):
// Home with no system connected, for an admin (Open Integrations) and an editor (ask an admin); the
// composer, the bell's popover and the reply box focused; Approve again on the seeded path (row 14a);
// Edit request while waiting (rows 9 and 9b); and the More menu and Archive dialog on the Floating
// level. SHOTS_DIR saves a screenshot of each (run next dev with IQ_SHOTS=1: no dev badge).
import { expect, test, type Page } from "@playwright/test";
import { act, stageAt } from "../test/stage";
import type { CrWorld } from "./fixtures/requests";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];
const CR = "/requests/?cr=CR-1042";

async function done(page: Page, name: string, width: number) {
  await noAxeViolations(page);
  const overflows = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflows, `${name} overflows horizontally at ${String(width)}`).toBe(false);
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/${name}-${String(width)}.png`, fullPage: true });
}

const STATES: {
  name: string;
  world?: Partial<CrWorld>;
  noConnection?: boolean;
  url: string;
  act: (page: Page) => Promise<void>;
}[] = [
  {
    name: "home-no-connection-admin",
    noConnection: true,
    url: "/",
    act: async (page) => {
      await expect(page.getByRole("link", { name: "Open Integrations" })).toBeVisible();
      await page.getByRole("textbox", { name: /Describe a change/ }).focus();
    },
  },
  {
    name: "home-no-connection-editor",
    world: { user: "lena.brandt" },
    noConnection: true,
    url: "/",
    act: async (page) => {
      await expect(page.getByText("Ask an admin to connect a system")).toBeVisible();
    },
  },
  {
    name: "home-composer-focused",
    url: "/",
    act: async (page) => {
      const box = page.getByRole("textbox", { name: /Describe a change/ });
      await box.focus();
      await page.keyboard.type("Pay 8% on closed deals");
    },
  },
  {
    name: "cr-foryou-bell-open",
    url: `${CR}&tab=foryou`,
    act: async (page) => {
      await page.getByRole("button", { name: /Updates in/ }).click();
      await expect(page.getByRole("dialog")).toBeVisible();
    },
  },
  {
    name: "cr-reply-focused",
    url: `${CR}&tab=conversation`,
    act: async (page) => {
      await page.getByRole("textbox").last().focus();
    },
  },
  {
    name: "cr-approve-again",
    world: {
      stage: "approved",
      superseded: true,
      crStage: stageAt({
        step: "approve",
        state: "action",
        label: "The behaviour needs your approval again",
        detail: "Finance was brought in, so contract v1 was superseded",
        action: act("Approve the behaviour", { tab: "simulate", at: "approve", primary: true }),
      }),
    },
    url: `${CR}&tab=simulate`,
    act: async (page) => {
      await expect(page.getByText(/Approve again to build the next version/)).toBeVisible();
    },
  },
  {
    name: "cr-edit-waiting-row9",
    world: {
      waiting: true,
      crStage: stageAt({
        step: "understand",
        state: "action",
        label: "Waiting on answers from Compensation",
        action: act("See the question", { tab: "foryou", primary: true }),
        secondary: act("Edit request", { kind: "edit" }),
      }),
    },
    url: CR,
    act: async (page) => {
      await expect(page.getByRole("button", { name: "Edit request" })).toBeVisible();
    },
  },
  {
    name: "cr-edit-waiting-row9b-editing",
    world: {
      waiting: true,
      crStage: stageAt({
        step: "understand",
        state: "action",
        label: "LOGIQ can't tell what kind of change this is",
        action: act("Edit request", { kind: "edit" }),
      }),
    },
    url: CR,
    act: async (page) => {
      await page.getByRole("button", { name: "Edit request" }).click();
      await expect(page.getByRole("textbox", { name: "Request" })).toBeFocused();
    },
  },
  {
    name: "cr-more-menu",
    world: { logiq: "understand" },
    url: CR,
    act: async (page) => {
      await page.getByRole("button", { name: "More for CR-1042" }).click();
      await expect(page.getByRole("menu")).toBeVisible();
    },
  },
  {
    name: "cr-archive-dialog",
    world: { logiq: "understand" },
    url: CR,
    act: async (page) => {
      await page.getByRole("button", { name: "More for CR-1042" }).click();
      await page.getByRole("menuitem", { name: "Archive request" }).click();
      await expect(page.getByRole("button", { name: "Keep it open" })).toBeFocused();
    },
  },
];

for (const state of STATES) {
  for (const size of WIDTHS) {
    test(`${state.name} at ${size.label}: 0 axe violations, no sideways scroll`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await page.emulateMedia({ reducedMotion: "reduce" });
      await mockRequests(
        page,
        crWorld(state.world ?? {}),
        state.noConnection ? { connections: [] } : {},
      );
      await page.goto(state.url);
      await state.act(page);
      // Let the layer's entrance settle (React Aria's popovers and the modal fade in).
      await page.waitForTimeout(300);
      await done(page, state.name, size.width);
    });
  }
}
