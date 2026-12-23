// The Jira intake screens (ADR 0011 §6, the approved jira-intake design):
// the store tile, the scope step with "Make CRs from", the Connected facts, and the connection
// page with "Waiting for an owner", "Make CRs from" and "Changed in Jira, not re-read". Each state is
// checked with axe at 0 violations at 1440, 880 and 390, and for overflow on the phone; then the flows:
// Check filter valid and refused, a refused save, and a reporter mapped through to released. The API
// is served from synthetic fixtures (PRD 12 §9). SHOTS_DIR saves a screenshot of every state.
import { expect, test, type Page, type Route } from "@playwright/test";
import {
  AS_EDITOR,
  CONNECTION,
  DISP,
  HELD,
  INTEGRATIONS,
  JIRA,
  JIRA_FILTER,
  JIRA_INTEGRATION,
  JIRA_TWO_SITES,
  mockApi,
  REQ,
  type Api,
} from "./fixtures/app-screens";
import { noAxeViolations, runShots, type Shot } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const integrations = [...INTEGRATIONS, JIRA_INTEGRATION];
const VIEWER = { user: "ola.nwosu", role: "viewer" } as const;
const BAD = "labels = inceptiq AND statuss != Done";
const REFUSED = "Field 'statuss' does not exist or you do not have permission to view it.";

/** Read 20 s ago, as the 30-s check leaves it. */
const read = (issues: number, components: number, extra: object = {}) => ({
  status: "ok",
  finished_at: new Date(Date.now() - 20_000).toISOString(),
  issues,
  components,
  ...extra,
});
const live = (c: typeof JIRA, stored: object[] = []) => ({
  ...c,
  sync: { resources: { [REQ]: read(142, 3, { stored }), [DISP]: read(38, 1) } },
});
const ON = live(JIRA);
const NO_FILTER = { ...ON, scope: { ...ON.scope, intake: null } };
const STORED = live(JIRA, [{ key: "REQ-7", cr_id: "CR-1042", at: "2026-11-15T10:58:00Z" }]);
const FRESH = { ...JIRA, enabled: false, scope: { all: false, resources: [REQ, DISP] }, sync: {} };

const SCOPE = "/integrations/?connect=jira&project=prj_comp";
const PAGE = "/integrations/?connection=con_jira";

/** The scope save: a dry run counts the matches (12, or 9 for a narrower filter); a filter with
 * "statuss" in it is refused with Jira's words, checked or saved. */
async function serveScopeSave(page: Page): Promise<void> {
  await page.route("**/api/projects/*/connections/con_jira", async (route: Route) => {
    if (route.request().method() !== "PUT") return route.fallback();
    const body = route.request().postDataJSON() as {
      scope: { intake?: { filter: string } | null };
      dry_run?: boolean;
    };
    const filter = body.scope.intake?.filter ?? "";
    if (filter.includes("statuss")) {
      return route.fulfill({ status: 422, json: { type: "filter_refused", detail: REFUSED } });
    }
    const matches = filter.includes("issuetype") ? 9 : 12;
    const intake = filter
      ? { filter, matches, since: new Date().toISOString(), saved_by: "sofia.lindqvist" }
      : null;
    return route.fulfill({ json: { ...ON, scope: { ...body.scope, intake } } });
  });
}

const scopeApi = (connections = [FRESH]): Api => ({ connections, integrations });
const pageApi = (over: Partial<Api> = {}): Api => ({
  connections: [ON],
  integrations,
  held: HELD,
  ...over,
});

async function openPicker(page: Page): Promise<void> {
  await page.getByRole("button", { name: /Who is Lena B\./ }).click();
  const dialog = page.getByRole("dialog", { name: "Lena B. in Jira is" });
  await expect(dialog.getByRole("searchbox", { name: "Filter people" })).toBeFocused();
}

async function saveLena(page: Page): Promise<void> {
  await openPicker(page);
  await page.getByRole("option", { name: /Lena Brandt/ }).click();
  await page.getByRole("button", { name: "This is Lena" }).click();
  await expect(page.getByText("Releasing at the next check")).toBeVisible();
}

/** The next check takes REQ-9 off the held list and, on the same tick, records its CR. */
async function releaseReq9(page: Page): Promise<void> {
  await page.route("**/api/projects/*/connections/*/held", (route) =>
    route.fulfill({ json: HELD.slice(1) }),
  );
  const released = [{ key: "REQ-9", cr_id: "CR-2000", at: new Date().toISOString() }];
  const on = {
    ...ON,
    sync: { resources: { ...ON.sync.resources, [REQ]: { ...read(142, 3), released } } },
  };
  await page.route("**/api/projects/*/connections", (route) => route.fulfill({ json: [on] }));
}

const SHOTS: Shot[] = [
  {
    name: "tile",
    url: "/integrations/",
    api: { connections: [CONNECTION], integrations },
    ready: "GitHub, Azure DevOps, Anaplan, Jira and Database connect today.",
    act: async (page) => {
      const tile = page.getByRole("listitem").filter({ hasText: "Sign in with Atlassian" });
      await expect(tile.getByText("Ready to connect")).toBeVisible();
      await expect(tile.getByText("Later")).toHaveCount(2);
    },
  },
  {
    name: "scope-empty",
    url: SCOPE,
    api: scopeApi(),
    ready: "3 projects on 1 site",
    act: async (page) => {
      await expect(page.getByRole("button", { name: "Check filter" })).toHaveCount(0);
    },
  },
  {
    name: "scope-valid",
    url: SCOPE,
    api: scopeApi(),
    ready: "3 projects on 1 site",
    act: async (page) => {
      await serveScopeSave(page);
      await page.getByRole("textbox", { name: /Make CRs from/ }).fill(JIRA_FILTER);
      await page.getByRole("button", { name: "Check filter" }).click();
      await expect(page.getByText("12 issues match today.")).toBeVisible();
    },
  },
  {
    name: "scope-invalid",
    url: SCOPE,
    api: scopeApi(),
    ready: "3 projects on 1 site",
    act: async (page) => {
      await serveScopeSave(page);
      const field = page.getByRole("textbox", { name: /Make CRs from/ });
      await field.fill(BAD);
      await page.getByRole("button", { name: "Use 2 projects" }).click();
      await expect(page.getByRole("main").getByRole("alert")).toHaveText(
        "Jira says: Field 'statuss' does not exist or you do not have permission to view it. Nothing was saved.",
      );
      await expect(field).toBeFocused();
      await expect(field).toHaveValue(BAD);
      await expect(field).toHaveAttribute("aria-invalid", "true");
    },
  },
  {
    name: "scope-two-sites",
    url: SCOPE,
    api: scopeApi([{ ...JIRA_TWO_SITES, enabled: false, scope: FRESH.scope, sync: {} }]),
    ready: "5 projects on 2 sites",
  },
  {
    name: "done",
    url: "/integrations/?connect=jira&step=done",
    api: { connections: [ON], integrations },
    ready: "Done. Jira is checked for changes every 30 s.",
  },
  { name: "page-healthy", url: PAGE, api: pageApi({ held: [] }), ready: "Edit filter" },
  {
    name: "page-no-filter",
    url: PAGE,
    api: pageApi({ connections: [NO_FILTER], held: [] }),
    ready: "Add a filter",
  },
  {
    name: "page-filter-edit",
    url: PAGE,
    api: pageApi({ held: [] }),
    ready: "Edit filter",
    act: async (page) => {
      await serveScopeSave(page);
      await page.getByRole("button", { name: "Edit filter" }).click();
      const field = page.getByRole("textbox", { name: "Filter (JQL)" });
      await expect(field).toBeFocused();
      await field.fill(`${JIRA_FILTER} AND issuetype in (Story, Task)`);
      await page.getByRole("button", { name: "Check filter" }).click();
      await expect(page.getByText("9 issues match today.")).toBeVisible();
    },
  },
  { name: "page-held", url: PAGE, api: pageApi(), ready: "Waiting for an owner" },
  {
    name: "page-picker",
    url: PAGE,
    api: pageApi(),
    ready: "Waiting for an owner",
    act: async (page) => {
      await openPicker(page);
      await page.getByRole("option", { name: /Lena Brandt/ }).click();
    },
  },
  {
    name: "page-releasing",
    url: PAGE,
    api: pageApi(),
    ready: "Waiting for an owner",
    act: async (page) => {
      await saveLena(page);
      await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
    },
  },
  {
    name: "page-released",
    url: PAGE,
    api: pageApi(),
    ready: "Waiting for an owner",
    act: async (page) => {
      await page.clock.install();
      await saveLena(page);
      await releaseReq9(page);
      await page.clock.fastForward("00:11");
      await expect(page.getByRole("link", { name: "CR-2000" })).toBeVisible();
      await expect(page.getByText("1 issue", { exact: true })).toBeVisible();
    },
  },
  {
    name: "page-stored",
    url: PAGE,
    api: pageApi({ connections: [STORED], held: [] }),
    ready: "Changed in Jira, not re-read",
  },
  {
    name: "page-viewer",
    url: PAGE,
    api: pageApi({
      status: VIEWER,
      connections: [AS_EDITOR(STORED)],
      held: HELD.map((h) => ({ ...h, reporter_account: null })),
    }),
    ready: /An admin says who each reporter is/,
    act: async (page) => {
      await expect(page.getByRole("button", { name: /This is/ })).toHaveCount(0);
      await expect(page.getByRole("button", { name: "Edit filter" })).toHaveCount(0);
      // Viewers get the in-scope projects' names and site, so the stored key links out too.
      await expect(page.getByText("Change requests")).toBeVisible();
      await expect(page.getByRole("link", { name: "REQ-7 (opens in Jira)" })).toBeVisible();
    },
  },
];

runShots(SHOTS);

test.describe("Jira intake flows", () => {
  test("Check filter, then save: a narrower filter counts again, a refused one says why", async ({
    page,
  }) => {
    await mockApi(page, scopeApi());
    await serveScopeSave(page);
    await page.goto(SCOPE);
    const field = page.getByRole("textbox", { name: /Make CRs from/ });
    await field.fill(BAD);
    await page.getByRole("button", { name: "Check filter" }).click();
    await expect(page.getByRole("main").getByRole("alert")).toContainText(
      "Jira says: Field 'statuss' does not exist",
    );
    await expect(page.getByRole("main").getByRole("alert")).not.toContainText("Nothing was saved.");
    await field.fill(JIRA_FILTER);
    await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
    await page.getByRole("button", { name: "Check filter" }).click();
    await expect(page.getByText("12 issues match today.")).toBeVisible();
    await page.getByRole("button", { name: "Use 2 projects" }).click();
    await expect(page).toHaveURL(/connect=jira&step=done/);
  });

  test("an admin maps a reporter: the confirm waits for a choice, then releasing, then released", async ({
    page,
  }) => {
    await page.clock.install();
    await mockApi(page, pageApi());
    const patched: unknown[] = [];
    await page.route("**/api/people/*", async (route) => {
      const body = route.request().postDataJSON() as object;
      patched.push(body);
      await route.fallback();
    });
    await page.goto(PAGE);
    await openPicker(page);
    await expect(page.getByRole("button", { name: "This is", exact: true })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    await page.getByRole("button", { name: "Cancel" }).click();
    await expect(page.getByRole("button", { name: /Who is Lena B\./ })).toBeFocused();
    await saveLena(page);
    expect(patched).toEqual([{ identities: { jira: "5f1a-lena" } }]);
    await noAxeViolations(page);
    await releaseReq9(page);
    await page.clock.fastForward("00:11");
    await expect(page.getByText(/^Released · CR-2000$/)).toBeVisible();
    await expect(page.getByRole("link", { name: "CR-2000" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-2000&tab=conversation",
    );
    await expect(
      page.getByText("REQ-9 released: it's now CR-2000, Lena Brandt's request."),
    ).toBeAttached();
    await expect(page.getByText(/Lena B\. in Jira is Lena Brandt · request made at/)).toBeVisible();
    await noAxeViolations(page);
  });
});
