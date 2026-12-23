// Home's project picker:
// the project is chosen on Home only, by its name in the headline; a first visit asks; each tab keeps
// its own project and new tabs start from the last choice. Mocked API routes (PRD 12 §9), axe at 0
// violations in every state. SHOTS_DIR saves a full-page screenshot of each.
import { expect, test, type Page } from "@playwright/test";
import type { Api } from "./fixtures/app-screens";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const COMP = { id: "prj_comp", slug: "comp-fy27", name: "Comp plan FY27" };
const SNOP = { id: "prj_snop", slug: "snop-2027", name: "S&OP 2027" };
const PARTNER = { id: "prj_partner", slug: "partner", name: "Partner commission" };
const ERP = { id: "prj_erp", slug: "erp", name: "ERP pricing rules" };
const FOUR = [COMP, SNOP, PARTNER, ERP];
const NINE = [
  ...FOUR,
  { id: "prj_fc", slug: "fc", name: "Forecast model refresh" },
  { id: "prj_cc", slug: "cc", name: "Customer credits policy" },
  { id: "prj_q", slug: "q", name: "Quota and accelerators FY27" },
  { id: "prj_rev", slug: "rev", name: "Revenue recognition FY27" },
  { id: "prj_t", slug: "t", name: "Territory realignment Q1" },
];
const LONG = {
  id: "prj_long",
  slug: "long",
  name: "Revenue recognition and partner commission alignment, FY27 to FY28",
};
const VIEWER = "marcus.delaney";

/** Signed in as `user` (an admin by default), with these projects and the CR-1042 world. The
 * sign-in survives a sign-out: the next status after one asks to sign in again, as the API would. */
async function open(page: Page, api: Api & { user?: string } = {}) {
  await mockRequests(page, crWorld({ user: api.user ?? "sofia.lindqvist" }), api);
  let signedOut = false;
  await page.route("**/api/auth/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/logout")) signedOut = true;
    if (path.endsWith("/login")) signedOut = false;
    if (path.endsWith("/status") && signedOut) {
      return route.fulfill({ json: { enabled: true, mode: "builtin", authenticated: false } });
    }
    if (path.endsWith("/status")) return route.fallback();
    return route.fulfill(path.endsWith("/login") ? { json: { token: "t" } } : { status: 204 });
  });
}

async function shot(page: Page, name: string) {
  await expect(page.locator('[data-entering="true"]')).toHaveCount(0);
  await noAxeViolations(page);
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/picker-${name}.png`, fullPage: true });
}

const headline = (page: Page) => page.getByRole("heading", { level: 1 });
const trigger = (page: Page, name: string) =>
  page.getByRole("button", { name: `Project: ${name}, change` });

/** The page header's project line: the name, then Change on Home. */
const projectLine = (page: Page) =>
  page.locator("header p", { has: page.getByRole("link", { name: "Change on Home" }) });

async function chooseInAsk(page: Page, name: string) {
  await page
    .getByRole("region", { name: "Projects in Kestrel Components" })
    .getByRole("button", { name, exact: true })
    .click();
}

test("1. a first visit with 4 projects asks; the choice survives a reload and a sign-in", async ({
  page,
}) => {
  await open(page, { projects: FOUR });
  await page.goto("/");
  await expect(headline(page)).toHaveText("Which project are you working in?");
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await shot(page, "ask-1440");
  await chooseInAsk(page, "S&OP 2027");
  await expect(headline(page)).toHaveAccessibleName("What should we change in S&OP 2027?");
  await expect(page.getByRole("textbox", { name: "Describe a change in S&OP 2027" })).toBeFocused();
  await expect(page).toHaveTitle("S&OP 2027 · Home · INCEPTIQ");
  await shot(page, "home-1440");
  await page.reload();
  await expect(trigger(page, "S&OP 2027")).toBeVisible();
  await page.getByRole("button", { name: "Account: Sofia Lindqvist" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await page.getByLabel("Username").fill("sofia.lindqvist");
  await page.getByLabel("Password").fill("secret");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(trigger(page, "S&OP 2027")).toBeVisible();
});

test("2. with 9 projects the ask filters by name", async ({ page }) => {
  await open(page, { projects: NINE });
  await page.goto("/");
  await page.getByRole("searchbox", { name: "Filter projects" }).fill("rev");
  const list = page.getByRole("region", { name: "Projects in Kestrel Components" });
  await expect(list.getByRole("button")).toHaveText(["Revenue recognition FY27", "New project"]);
  await shot(page, "ask-filtered-1440");
});

test("3. the picker on Home: type and Enter to choose, Esc returns focus, viewers can't create", async ({
  page,
}) => {
  await open(page, { projects: FOUR });
  await page.goto("/");
  await chooseInAsk(page, "Comp plan FY27");
  await trigger(page, "Comp plan FY27").click();
  const picker = page.getByRole("dialog", { name: "Choose a project" });
  await expect(picker.getByRole("searchbox", { name: "Search projects" })).toBeFocused();
  await expect(picker.getByRole("option", { name: "Comp plan FY27" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await shot(page, "open-1440");
  await page.keyboard.type("par");
  await page.keyboard.press("Enter");
  await expect(picker).toHaveCount(0);
  await expect(headline(page)).toHaveAccessibleName("What should we change in Partner commission?");
  await expect(trigger(page, "Partner commission")).toBeFocused();
  await expect(page.getByText("Now in Partner commission.")).toBeAttached();
  await trigger(page, "Partner commission").click();
  await page.keyboard.type("zzz");
  await expect(
    picker.getByText("No project matches “zzz”. Create it with New project."),
  ).toBeVisible();
  await shot(page, "open-nomatch-1440");
  await page.keyboard.press("Escape");
  await expect(picker).toHaveCount(0);
  await expect(trigger(page, "Partner commission")).toBeFocused();
});

test("3b. a viewer's picker lists every project and offers no New project", async ({ page }) => {
  await open(page, { projects: FOUR, user: VIEWER });
  await page.goto("/");
  await chooseInAsk(page, "Comp plan FY27");
  await trigger(page, "Comp plan FY27").click();
  const picker = page.getByRole("dialog", { name: "Choose a project" });
  await expect(picker.getByRole("option")).toHaveCount(4);
  await expect(picker.getByRole("button", { name: "New project" })).toHaveCount(0);
  await shot(page, "open-viewer-1440");
});

test("4. with exactly one project there's no ask, and a viewer reads the name as text", async ({
  page,
}) => {
  await open(page, { projects: [COMP], user: VIEWER });
  await page.goto("/");
  await expect(headline(page)).toHaveText("What should we change in Comp plan FY27?");
  await expect(page.getByRole("button", { name: /^Project:/ })).toHaveCount(0);
  await shot(page, "one-viewer-1440");
});

test("5. with no projects an admin is asked to create one, and a viewer is told who to ask", async ({
  page,
  browser,
}) => {
  await open(page, { projects: [] });
  await page.goto("/");
  await expect(headline(page)).toHaveText("Create your first project");
  await expect(page.getByRole("button", { name: "New project" })).toBeVisible();
  await shot(page, "none-admin-1440");
  const other = await browser.newContext();
  const viewer = await other.newPage();
  await open(viewer, { projects: [], user: VIEWER });
  await viewer.goto("/");
  await expect(headline(viewer)).toHaveText("There's no project yet");
  await expect(viewer.getByText(/Ask Sofia Lindqvist\./)).toBeVisible();
  await shot(viewer, "none-member-1440");
  await other.close();
});

test("6. Requests names its project; Change on Home opens the picker and leaves no parameter", async ({
  page,
}) => {
  await open(page, { projects: FOUR });
  await page.goto("/");
  await chooseInAsk(page, "Comp plan FY27");
  await page.getByRole("link", { name: "Requests" }).click();
  await expect(projectLine(page)).toHaveText(/^Project: Comp plan FY27\s*·\s*Change on Home$/);
  await expect(page).toHaveTitle("Comp plan FY27 · Requests · INCEPTIQ");
  await shot(page, "requests-1440");
  await page.getByRole("link", { name: "Change on Home" }).click();
  const picker = page.getByRole("dialog", { name: "Choose a project" });
  await expect(picker.getByRole("searchbox", { name: "Search projects" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(picker).toHaveCount(0);
  await expect(page).toHaveURL(/\/$/);
  expect(new URL(page.url()).searchParams.has("choose")).toBe(false);
});

test("7. a new tab starts on the last choice; changing it there leaves the first tab alone", async ({
  page,
  context,
}) => {
  await open(page, { projects: FOUR });
  await page.goto("/");
  await chooseInAsk(page, "S&OP 2027");
  const second = await context.newPage();
  await open(second, { projects: FOUR });
  await second.goto("/");
  await expect(trigger(second, "S&OP 2027")).toBeVisible();
  await trigger(second, "S&OP 2027").click();
  await second.getByRole("option", { name: "ERP pricing rules" }).click();
  await expect(trigger(second, "ERP pricing rules")).toBeVisible();
  await page.goto("/requests/");
  await expect(projectLine(page)).toHaveText(/S&OP 2027\s*·\s*Change on Home/);
  await shot(page, "first-tab-requests-1440");
});

test("8. opening a CR in another project names that project, and Home is unchanged", async ({
  page,
}) => {
  await open(page, { projects: FOUR });
  await page.goto("/");
  await chooseInAsk(page, "S&OP 2027");
  await page.goto("/requests/?cr=CR-1042");
  await expect(page.getByText(/CR-1042 · Comp plan FY27 · raised by/)).toBeVisible();
  await shot(page, "cr-1440");
  await page.goto("/");
  await expect(trigger(page, "S&OP 2027")).toBeVisible();
});

test("9. New project from Home's picker lands on the Business profile, and Home names it", async ({
  page,
}) => {
  await open(page, { projects: FOUR });
  await page.goto("/");
  await chooseInAsk(page, "Comp plan FY27");
  await trigger(page, "Comp plan FY27").click();
  await page
    .getByRole("dialog", { name: "Choose a project" })
    .getByRole("button", { name: "New project" })
    .click();
  const dialog = page.getByRole("dialog", { name: "New project" });
  await expect(dialog.getByText(/can choose it on Home/)).toBeVisible();
  await shot(page, "new-project-1440");
  await dialog.getByRole("textbox", { name: "Name" }).fill("Comp plan FY28");
  await dialog.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/settings\/profile\/$/);
  await expect(page.getByRole("heading", { name: "People in Comp plan FY28" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add a person" })).toBeFocused();
  await expect(
    page.getByRole("status").filter({
      hasText: "Created Comp plan FY28 and switched to it. Add its people here.",
    }),
  ).toBeAttached();
  await page.getByRole("link", { name: /^Kestrel Components\s?: Home$/ }).click();
  await expect(headline(page)).toHaveAccessibleName("What should we change in Comp plan FY28?");
});

test("10. a stored choice the API no longer lists asks again, naming it", async ({ page }) => {
  await open(page, { projects: FOUR });
  await page.addInitScript(() => {
    if (!window.sessionStorage.getItem("seeded")) {
      window.sessionStorage.setItem("seeded", "1");
      window.localStorage.setItem(
        "iq_project:sofia.lindqvist",
        JSON.stringify({ slug: "comp-fy26", name: "Comp plan FY26" }),
      );
    }
  });
  await page.goto("/");
  await expect(headline(page)).toHaveText("Which project are you working in?");
  await expect(
    page.getByText(
      "Comp plan FY26, the project you had last time, isn't in Kestrel Components any more.",
    ),
  ).toBeVisible();
  await shot(page, "stale-1440");
});

test("11. Requests with nothing chosen asks for a project first, and its button goes to the ask", async ({
  page,
}) => {
  await open(page, { projects: FOUR });
  await page.goto("/requests/");
  await expect(page.getByText("Choose a project first")).toBeVisible();
  await shot(page, "needs-1440");
  await page.getByRole("link", { name: "Choose a project" }).click();
  await expect(headline(page)).toHaveText("Which project are you working in?");
  await expect(headline(page)).toBeFocused();
});

test("12. the top bar has no project switcher", async ({ page }) => {
  await open(page, { projects: FOUR });
  await page.goto("/integrations/");
  await expect(page.getByRole("link", { name: /^Kestrel Components\s?: Home$/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /switch project/ })).toHaveCount(0);
  await expect(page.getByRole("banner").getByRole("button", { name: /project/i })).toHaveCount(0);
});

test("13. at 390 the picker spans the width, a long name wraps with its ?, nothing scrolls sideways", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, { projects: [LONG, COMP] });
  await page.goto("/");
  await chooseInAsk(page, LONG.name);
  const name = trigger(page, LONG.name);
  await expect(name).toBeVisible();
  const box = await name.boundingBox();
  const mark = await name.locator("span").last().boundingBox();
  expect(box && mark).toBeTruthy();
  if (box && mark) {
    expect(box.height).toBeGreaterThan(mark.height * 1.5); // the name wraps
    expect(mark.y + mark.height).toBeGreaterThan(box.y + box.height - mark.height); // "?" is last
  }
  const overflows = () =>
    page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(await overflows()).toBe(false);
  await shot(page, "long-390");
  await name.click();
  const picker = page.getByRole("dialog", { name: "Choose a project" });
  await expect(page.locator('[data-entering="true"]')).toHaveCount(0);
  const sheet = await picker.boundingBox();
  expect(sheet?.width).toBeGreaterThanOrEqual(390 - 16 - 2);
  expect(await overflows()).toBe(false);
  await shot(page, "open-390");
});

interface State {
  name: string;
  url: string;
  api: Api & { user?: string };
  /** The tab's project before the page loads. */
  tab?: { slug: string; name: string };
  ready: (page: Page) => ReturnType<Page["getByText"]>;
}

const STATES: State[] = [
  { name: "ask", url: "/", api: { projects: FOUR }, ready: (p) => p.getByText("Which project") },
  { name: "ask-9", url: "/", api: { projects: NINE }, ready: (p) => p.getByText("9 projects") },
  {
    name: "home",
    url: "/",
    api: { projects: FOUR },
    tab: COMP,
    ready: (p) => p.getByRole("heading", { name: "Recent" }),
  },
  {
    name: "open",
    url: "/?choose=project",
    api: { projects: FOUR },
    tab: COMP,
    ready: (p) => p.getByRole("dialog", { name: "Choose a project" }),
  },
  {
    name: "none-admin",
    url: "/",
    api: { projects: [] },
    ready: (p) => p.getByText("Create your first project"),
  },
  {
    name: "none-member",
    url: "/",
    api: { projects: [], user: VIEWER },
    ready: (p) => p.getByText("There's no project yet"),
  },
  {
    name: "needs",
    url: "/requests/",
    api: { projects: FOUR },
    ready: (p) => p.getByText("Choose a project first"),
  },
  {
    name: "requests",
    url: "/requests/",
    api: { projects: FOUR },
    tab: COMP,
    ready: (p) => p.getByRole("link", { name: "Change on Home" }),
  },
  {
    name: "integrations",
    url: "/integrations/",
    api: { projects: FOUR },
    tab: COMP,
    ready: (p) => p.getByRole("link", { name: "Change on Home" }),
  },
];

for (const state of STATES) {
  for (const width of [1440, 390]) {
    test(`${state.name} at ${String(width)}: 0 axe violations, no sideways scroll`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: width > 400 ? 900 : 844 });
      await open(page, state.api);
      if (state.tab) {
        const tab = JSON.stringify({ login: state.api.user ?? "sofia.lindqvist", ...state.tab });
        await page.addInitScript((value) => {
          if (!window.sessionStorage.getItem("iq_project")) {
            window.sessionStorage.setItem("iq_project", value);
          }
        }, tab);
      }
      await page.goto(state.url);
      await expect(state.ready(page).first()).toBeVisible();
      await shot(page, `${state.name}-${String(width)}`);
      const overflows = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(overflows).toBe(false);
    });
  }
}
