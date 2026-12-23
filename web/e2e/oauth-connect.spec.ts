// The OAuth connect screens (the oauth-connect design; the parked device code
// isn't built), each state checked with axe at 0 violations at 1440, 880 and 390, and for overflow on the
// phone; then the keyboard paths. The API is served from synthetic fixtures; the vendor's sign-in is a
// stand-in page. SHOTS_DIR saves a screenshot of every state.
import { expect, test, type Route } from "@playwright/test";
import {
  ANAPLAN,
  AS_EDITOR,
  CONNECTION,
  ENDED,
  FRESH,
  mockApi,
  type Api,
} from "./fixtures/app-screens";
import { noAxeViolations, runShots, serveVendor, tabTo, type Shot } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const EDITOR = { user: "aisha.karim", role: "editor" } as const;
const VIEWER = { user: "marcus.delaney", role: "viewer" } as const;
const FAILED = { ...CONNECTION, health: "failed" as const, health_detail: "No installation left." };
const ANAPLAN_ON = {
  ...ANAPLAN,
  enabled: true,
  health: "ok" as const,
  scope: {
    all: false,
    resources: ["KestrelSandbox/CompPlansandbox", "KestrelSandbox/Forecastsandbox"],
  },
  sync: {
    resources: {
      "KestrelSandbox/CompPlansandbox": { status: "ok", finished_at: "2026-11-13T10:52:44Z" },
    },
  },
};
const GITHUB = "/integrations/?connect=github&project=prj_comp";
const ANAPLAN_RETURN = "/integrations/?connect=anaplan&project=prj_comp";
const PAGE = "/integrations/?connection=con_github";

const SHOTS: Shot[] = [
  {
    name: "1-first",
    url: "/integrations/",
    api: { connections: [] },
    ready: "Nothing connected yet",
  },
  { name: "1-connected", url: "/integrations/", ready: "1 connected" },
  {
    name: "1-reconnect",
    url: "/integrations/",
    api: { connections: [ENDED] },
    ready: "Reconnect GitHub",
  },
  {
    name: "1-editor",
    url: "/integrations/",
    api: { status: EDITOR, connections: [AS_EDITOR(CONNECTION)] },
    ready: /Only admins connect/,
  },
  {
    name: "1-store-failed",
    url: "/integrations/",
    api: { integrations: "fail" },
    ready: "The store didn't load",
  },
  { name: "1-filter-planning", url: "/integrations/?filter=planning", ready: "Showing 1 of 7" },
  {
    name: "2-signin",
    url: "/integrations/?connect=github&step=signin",
    api: { connections: [] },
    ready: /You'll pick repositories on GitHub/,
  },
  {
    name: "2-repos",
    url: GITHUB,
    api: { connections: [FRESH] },
    ready: "Connected as sofia-kestrel · on kestrel-co",
  },
  {
    name: "2-done",
    url: "/integrations/?connect=github&step=done",
    ready: /GitHub is connected to/,
  },
  { name: "2-declined", url: `${GITHUB}&error=denied`, ready: "You declined on GitHub" },
  { name: "2-pending", url: `${GITHUB}&error=pending`, ready: "Waiting for an owner on GitHub" },
  { name: "2-state", url: `${GITHUB}&error=state`, ready: "The sign-in couldn't finish" },
  {
    name: "2-not-installed",
    url: `${GITHUB}&error=not_installed`,
    ready: "INCEPTIQ isn't installed where you can reach it",
  },
  { name: "2-unknown", url: `${GITHUB}&error=xyzzy`, ready: "Connecting GitHub failed" },
  {
    name: "2-not-connected",
    url: "/integrations/?connect=github&step=scope",
    api: { connections: [] },
    ready: /isn't connected to/,
  },
  {
    name: "2-none-granted",
    url: GITHUB,
    api: { connections: [{ ...FRESH, resources: [] }] },
    ready: "This account can't read any repos",
  },
  {
    name: "3-signin",
    url: "/integrations/?connect=anaplan&step=signin",
    ready: "Sign in with Anaplan",
  },
  {
    name: "3-models",
    url: ANAPLAN_RETURN,
    api: { connections: [ANAPLAN] },
    ready: /Which models does/,
  },
  {
    name: "3-no-models",
    url: ANAPLAN_RETURN,
    api: { connections: [{ ...ANAPLAN, resources: [] }] },
    ready: "This account can't read any models",
  },
  { name: "3-declined", url: `${ANAPLAN_RETURN}&error=denied`, ready: "You declined on Anaplan" },
  { name: "3-state", url: `${ANAPLAN_RETURN}&error=state`, ready: "The sign-in couldn't finish" },
  {
    name: "3-done",
    url: "/integrations/?connect=anaplan&step=done",
    api: { connections: [CONNECTION, ANAPLAN_ON] },
    ready: /Anaplan is connected to/,
  },
  { name: "4-github-admin", url: PAGE, ready: "Disconnect" },
  {
    name: "4-github-admin-reconnect",
    url: PAGE,
    api: { connections: [ENDED] },
    ready: "GitHub needs reconnecting",
  },
  {
    name: "4-github-admin-disconnect",
    url: PAGE,
    ready: "Disconnect",
    act: async (page) => {
      await page.getByRole("button", { name: "Disconnect" }).click();
      await expect(page.getByRole("heading", { name: /Disconnect GitHub from/ })).toBeFocused();
    },
  },
  {
    name: "4-github-admin-asked",
    url: PAGE,
    api: {
      connections: [
        { ...ENDED, reconnect_request: { by: "aisha.karim", at: "2026-11-13T08:20:00Z" } },
      ],
    },
    ready: /Aisha Karim asked for a reconnect at/,
  },
  {
    name: "4-github-editor-reconnect",
    url: PAGE,
    api: { status: EDITOR, connections: [AS_EDITOR(ENDED)] },
    ready: "Ask an admin to reconnect",
  },
  {
    name: "4-github-editor-asked",
    url: PAGE,
    api: { status: EDITOR, connections: [AS_EDITOR(ENDED)] },
    ready: "Ask an admin to reconnect",
    act: async (page) => {
      await page.getByRole("button", { name: "Ask an admin to reconnect" }).click();
      await expect(page.getByText(/You asked Sofia Lindqvist at/)).toBeVisible();
    },
  },
  {
    name: "4-github-editor",
    url: PAGE,
    api: { status: EDITOR, connections: [AS_EDITOR(CONNECTION)] },
    ready: /only admins change it/,
  },
  {
    name: "4-anaplan-admin",
    url: "/integrations/?connection=con_anaplan",
    api: { connections: [CONNECTION, ANAPLAN_ON] },
    ready: /Models/,
  },
  {
    name: "4-github-failed",
    url: PAGE,
    api: { connections: [FAILED] },
    ready: "INCEPTIQ can't read GitHub",
  },
  {
    name: "4-github-viewer-failed",
    url: PAGE,
    api: { status: VIEWER, connections: [AS_EDITOR(FAILED)] },
    ready: "Only an admin can reconnect it: Sofia Lindqvist.",
    act: async (page) => {
      await expect(page.getByRole("button", { name: /reconnect/i })).toHaveCount(0);
    },
  },
  {
    name: "4-github-access-removed",
    url: PAGE,
    api: { connections: [{ ...CONNECTION, missing: ["kestrel-co/gone"] }] },
    ready: /can no longer read/,
  },
  {
    name: "4-github-unused",
    url: PAGE,
    api: { connections: [{ ...CONNECTION, scope: { all: false, resources: [] } }] },
    ready: /doesn't use any of these repos yet/,
  },
  {
    name: "4-access-updated",
    url: "/integrations/?connect=github&updated=1",
    ready: /Repository access changed/,
  },
  {
    name: "4-gone",
    url: "/integrations/?connection=con_gone",
    ready: "This connection isn't here any more",
  },
  { name: "5-home-admin", url: "/", api: { connections: [ENDED] }, ready: "Reconnect GitHub" },
  {
    name: "5-home-editor",
    url: "/",
    api: { status: EDITOR, connections: [AS_EDITOR(ENDED)] },
    ready: "Ask an admin to reconnect",
  },
  {
    name: "5-home-asked",
    url: "/",
    api: { status: EDITOR, connections: [AS_EDITOR(ENDED)] },
    ready: "Ask an admin to reconnect",
    act: async (page) => {
      await page.getByRole("button", { name: "Ask an admin to reconnect" }).press("Enter");
      await expect(page.getByText(/You asked Sofia Lindqvist at/)).toBeVisible();
    },
  },
];

runShots(SHOTS);

test("a failed re-check says so, and Check again runs it again", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await mockApi(page);
  const failRefresh = (route: Route) =>
    route.fulfill({
      status: 502,
      contentType: "application/json",
      body: '{"detail":"Timed out."}',
    });
  await page.route("**/connections/*/refresh", failRefresh);
  await page.goto(PAGE);
  await expect(page.getByText("Couldn't re-check on GitHub just now")).toBeVisible();
  await noAxeViolations(page);
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/4-github-stale-1440.png`, fullPage: true });
  await page.unroute("**/connections/*/refresh", failRefresh);
  await tabTo(page, page.getByRole("button", { name: "Check again" }), 40);
  await page.keyboard.press("Enter");
  await expect(page.getByText("Couldn't re-check on GitHub just now")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1, name: /GitHub/ })).toBeFocused();
});

test("keyboard: Connect GitHub opens Sign in with GitHub, which leaves for GitHub", async ({
  page,
}) => {
  await mockApi(page, { connections: [] });
  await serveVendor(page);
  await page.goto("/integrations/");
  await tabTo(page, page.getByRole("link", { name: "Connect GitHub" }), 40);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/connect=github&step=signin/);
  await expect(page.getByRole("heading", { name: "Sign in with GitHub" })).toBeFocused();
  await tabTo(page, page.getByRole("button", { name: "Sign in with GitHub" }), 20);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/vendor\.example\/github\/authorize/);
});

test("keyboard: pick repos and Use them; focus lands on Connected", async ({ page }) => {
  await mockApi(page, { connections: [FRESH] });
  await page.goto(GITHUB);
  await expect(page.getByRole("heading", { name: /Which repos does/ })).toBeFocused();
  await tabTo(page, page.getByRole("checkbox", { name: "kestrel-co/erpnext" }), 10);
  await page.keyboard.press("Space");
  await tabTo(page, page.getByRole("button", { name: "Use 1 repo" }), 10);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: /GitHub is connected to/ })).toBeFocused();
});

test("keyboard: Disconnect asks in place, and Cancel puts it back", async ({ page }) => {
  await mockApi(page);
  await page.goto(PAGE);
  await tabTo(page, page.getByRole("button", { name: "Disconnect" }), 40);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: /Disconnect GitHub from/ })).toBeFocused();
  await tabTo(page, page.getByRole("button", { name: "Cancel" }), 5);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Disconnect" })).toBeVisible();
});

test("keyboard: Reconnect in Home's banner leaves for the sign-in", async ({ page }) => {
  await mockApi(page, { connections: [ENDED] });
  await serveVendor(page);
  await page.goto("/");
  await tabTo(page, page.getByRole("button", { name: "Reconnect GitHub" }), 20);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/vendor\.example\/github\/authorize/);
});

test("keyboard: Sign in with Anaplan leaves for Anaplan", async ({ page }) => {
  await mockApi(page);
  await serveVendor(page);
  await page.goto("/integrations/?connect=anaplan&step=signin");
  await tabTo(page, page.getByRole("button", { name: "Sign in with Anaplan" }), 20);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/vendor\.example\/anaplan\/authorize/);
});

test("the store filter lives in the URL", async ({ page }) => {
  await mockApi(page);
  await page.goto("/integrations/");
  await page.getByRole("radio", { name: /Tickets/ }).click();
  await expect(page).toHaveURL(/filter=tickets/);
  await expect(page.getByRole("radio", { name: /Tickets/ })).toBeChecked();
  await expect(page.getByText("Showing 2 of 7")).toBeVisible();
});

// Every ConnectButton says "Opening <Name>…" inside itself while it starts, with a hidden status and
// nothing beside it: the tile's and the list's Reconnect, Sign in, the account card's Sign in again,
// the page's and Home's Reconnect. The connect POST is held, so the state stays for axe and the shot.
const OPENING: [name: string, url: string, api: Api, label: string][] = [
  ["tile", "/integrations/", { connections: [ENDED] }, "Reconnect GitHub"],
  [
    "signin",
    "/integrations/?connect=github&step=signin",
    { connections: [] },
    "Sign in with GitHub",
  ],
  ["account", GITHUB, { connections: [FRESH] }, "Sign in again"],
  ["page", PAGE, { connections: [ENDED] }, "Reconnect GitHub"],
  ["home", "/", { connections: [ENDED] }, "Reconnect GitHub"],
];

for (const [name, url, api, label] of OPENING) {
  for (const width of [1440, 390]) {
    test(`opening from ${name} at ${String(width)}: in the button, 0 axe violations`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: width < 400 ? 844 : 900 });
      await mockApi(page, api);
      await page.route("**/integrations/*/connect", () => undefined); // never answers
      await page.goto(url);
      await page.getByRole("button", { name: label }).filter({ visible: true }).first().click();
      await expect(page.getByRole("button", { name: "Opening GitHub…" })).toBeVisible();
      await expect(page.getByRole("status").filter({ hasText: "Opening GitHub…" })).toHaveClass(
        /sr-only/,
      );
      await noAxeViolations(page);
      const dir = process.env.SHOTS_DIR;
      if (dir) {
        const path = `${dir}/6-opening-${name}-${String(width)}.png`;
        await page.screenshot({ path, fullPage: true });
      }
    });
  }
}
