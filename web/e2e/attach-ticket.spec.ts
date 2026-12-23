// Home's Attach, against
// mocked API routes typed from the contract (PRD 12 §9). Every state is checked with axe at 0
// violations at 1440, 880 and 390, and for overflow on the phone: Attach disabled with no ticket
// system connected, disabled with nothing waiting, the picker open, and the box filled with its mark.
// Then the flow: choosing a ticket fills the box, keeps the words editable, and the send carries
// `ticket`; removing the mark sends the same words with nothing behind them.
import { expect, test, type Page } from "@playwright/test";
import { noneWaiting, tickets, WAITING } from "../test/cr-tickets-api";
import { INTEGRATIONS, JIRA_INTEGRATION, type Api } from "./fixtures/app-screens";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const BOX = "Describe a change in Commission FY27";
const REQ_14 = /REQ-14 Commission on renewals is paid twice/;
/** Jira is installed, so its own name is there for the reason to read. */
const INSTALLED = [...INTEGRATIONS, JIRA_INTEGRATION];

const open = async (page: Page) => {
  await page.getByRole("button", { name: "Attach" }).click();
  await expect(page.getByRole("option", { name: REQ_14 })).toBeVisible();
};

const choose = async (page: Page) => {
  await open(page);
  await page.getByRole("option", { name: REQ_14 }).click();
  await expect(page.getByRole("textbox", { name: BOX })).toHaveValue(/Commission on renewals/);
};

interface Shot {
  name: string;
  api: Api;
  ready: string | RegExp;
  act?: (page: Page) => Promise<void>;
}

const SHOTS: Shot[] = [
  {
    name: "not-connected",
    api: { integrations: INSTALLED },
    ready: "Text only for now",
  },
  {
    name: "none-waiting",
    api: { integrations: INSTALLED, tickets: noneWaiting() },
    ready: "Nothing is waiting in Jira",
  },
  {
    name: "picker-open",
    api: { integrations: INSTALLED, tickets: tickets() },
    ready: "Describe a change",
    act: open,
  },
  {
    name: "capped",
    api: {
      integrations: INSTALLED,
      tickets: tickets({ tickets: WAITING, waiting: 1432, limit: 2 }),
    },
    ready: "Describe a change",
    act: open,
  },
  {
    name: "attached",
    api: { integrations: INSTALLED, tickets: tickets() },
    ready: "Describe a change",
    act: choose,
  },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`attach ${shot.name} at ${size.label}: renders with 0 axe violations`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await page.emulateMedia({ reducedMotion: "reduce" });
      await mockRequests(page, crWorld({ stage: "none" }), shot.api);
      await page.goto("/");
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.act) await shot.act(page);
      await noAxeViolations(page);
      if (size.width < 400) {
        const overflows = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(overflows, `Attach ${shot.name} overflows horizontally`).toBe(false);
      }
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({
          path: `${dir}/attach-${shot.name}-${size.label}.png`,
          fullPage: true,
        });
    });
  }
}

/** Every change request posted while the page ran. */
function posted(page: Page): unknown[] {
  const sent: unknown[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && new URL(request.url()).pathname.endsWith("/crs"))
      sent.push(request.postDataJSON());
  });
  return sent;
}

test("a chosen ticket fills the box, stays editable, and the send carries it", async ({ page }) => {
  await mockRequests(page, crWorld({ stage: "none" }), {
    integrations: INSTALLED,
    tickets: tickets(),
  });
  const sent = posted(page);
  await page.goto("/");
  await choose(page);
  const box = page.getByRole("textbox", { name: BOX });
  await expect(box).toBeFocused();
  await expect(page.getByText("From REQ-14")).toBeVisible();
  await box.press("End");
  await box.pressSequentially(" Renewals only.");
  await box.press("Enter");
  await expect(page).toHaveURL(/\/requests\/\?cr=CR-1042&tab=foryou/);
  expect(sent).toEqual([
    {
      text: `${WAITING[0]?.request ?? ""} Renewals only.`,
      auto_route_departments: [],
      auto_route_people: [],
      ticket: { system: "jira", key: "REQ-14" },
    },
  ]);
});

test("removing the mark sends the same words with no ticket behind them", async ({ page }) => {
  await mockRequests(page, crWorld({ stage: "none" }), {
    integrations: INSTALLED,
    tickets: tickets(),
  });
  const sent = posted(page);
  await page.goto("/");
  await choose(page);
  await page.getByRole("button", { name: "Don't link this request to REQ-14" }).click();
  await expect(page.getByText("From REQ-14")).toBeHidden();
  const box = page.getByRole("textbox", { name: BOX });
  await expect(box).toBeFocused();
  await box.press("Enter");
  await expect(page).toHaveURL(/\/requests\/\?cr=CR-1042/);
  expect(sent).toEqual([
    {
      text: WAITING[0]?.request ?? "",
      auto_route_departments: [],
      auto_route_people: [],
    },
  ]);
});
