// Azure DevOps by a personal access token (ADR 0019 §11): the sign-in step with its quiet link, the
// token form, a refusal, the connection page for a token row (admin and viewer), each checked with axe
// at 0 violations at 1440, 880 and 390; then the flow, "Use a personal access token instead", Save
// and test, the scope step. The API is mocked (page.route, PRD 12 §9). SHOTS_DIR saves screenshots.
import { expect, test, type Page } from "@playwright/test";
import {
  AZ_FRESH,
  AZ_INTEGRATION,
  AZ_ON,
  AZ_REFUSED,
  AZ_SIGN_IN_FAILED,
  AZ_UNANSWERED,
} from "../test/token-fixtures";
import { AS_EDITOR, INTEGRATIONS, mockApi, type Api } from "./fixtures/app-screens";
import { runShots, type Shot } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const integrations = [...INTEGRATIONS, AZ_INTEGRATION];
const SIGNIN = "/integrations/?connect=azure_devops&step=signin";
const TOKEN = `${SIGNIN}&with=token`;
const PAGE = "/integrations/?connection=con_az";
const CREDENTIALS = "**/api/projects/*/connections/azure_devops/credentials";
const api = (connections: Api["connections"]): Api => ({ connections, integrations });

/** The credentials POST answers this refusal (422). */
const refuse = (body: object) => async (page: Page) => {
  await page.route(CREDENTIALS, (route) =>
    route.fulfill({
      status: 422,
      json: { type: "credentials_refused", privileges: [], errors: [], detail: "x", ...body },
    }),
  );
};

async function fill(page: Page) {
  await page.getByLabel("Organization").fill("kestrel-co");
  await page.getByLabel("Personal access token").fill("pat-s3cret");
  await page.getByRole("button", { name: "Save and test" }).click();
}

const SHOTS: Shot[] = [
  { name: "az-signin", url: SIGNIN, api: api([]), ready: "Use a personal access token instead" },
  {
    name: "az-token-form",
    url: TOKEN,
    api: api([]),
    ready: "Connect with a personal access token",
  },
  {
    name: "az-token-refused",
    url: TOKEN,
    api: api([]),
    ready: "Connect with a personal access token",
    before: refuse({ reason: "auth_refused" }),
    act: async (page) => {
      await fill(page);
      await expect(page.getByText("Azure DevOps refused this token.")).toBeVisible();
    },
  },
  {
    name: "az-token-unknown-org",
    url: TOKEN,
    api: api([]),
    ready: "Connect with a personal access token",
    before: refuse({ reason: "invalid_field", errors: [{ field: "organization" }] }),
    act: async (page) => {
      await fill(page);
      await expect(page.getByText("No organization by that name.")).toBeVisible();
    },
  },
  {
    name: "az-scope",
    url: "/integrations/?connect=azure_devops&step=scope",
    api: api([AZ_FRESH]),
    ready: "Which repos does Commission FY27 use?",
  },
  { name: "az-pat-row", url: PAGE, api: api([AZ_ON]), ready: "Personal access token" },
  {
    name: "az-pat-paste",
    url: PAGE,
    api: api([AZ_ON]),
    ready: "Personal access token",
    act: async (page) => {
      await page.getByRole("button", { name: "Paste a new token" }).click();
      await expect(page.getByRole("heading", { name: "Paste a new token" })).toBeFocused();
    },
  },
  {
    name: "az-pat-refused",
    url: PAGE,
    api: api([AZ_REFUSED]),
    ready: "Azure DevOps refused the token",
  },
  {
    name: "az-pat-unanswered",
    url: PAGE,
    api: api([AZ_UNANSWERED]),
    ready: "Azure DevOps didn't answer",
  },
  {
    name: "az-sign-in-failed",
    url: PAGE,
    api: api([AZ_SIGN_IN_FAILED]),
    ready: "Reconnect Azure DevOps",
  },
  {
    name: "az-pat-refused-viewer",
    url: PAGE,
    api: {
      ...api([AS_EDITOR(AZ_REFUSED)]),
      status: { user: "ola.nwosu", role: "viewer" },
    },
    ready: "Ask an admin to paste a new token.",
  },
];

runShots(SHOTS);

test("Use a personal access token instead, Save and test, then the scope step", async ({
  page,
}) => {
  await mockApi(page, api([]));
  let sent = "";
  await page.route(CREDENTIALS, async (route) => {
    sent = route.request().postData() ?? "";
    // From here on the project has the token's connection.
    await page.route("**/api/projects/*/connections", (r) => r.fulfill({ json: [AZ_FRESH] }));
    await route.fulfill({ json: AZ_FRESH });
  });
  await page.goto(SIGNIN);
  await expect(page.getByRole("heading", { name: "Sign in with Microsoft" })).toBeVisible();
  // Microsoft sign-in stays the primary; the token is a quiet link.
  await expect(page.getByRole("button", { name: /Sign in with Microsoft/ })).toBeVisible();
  await page.getByRole("link", { name: "Use a personal access token instead" }).click();
  await expect(page).toHaveURL(/with=token/);
  await expect(
    page.getByRole("heading", { name: "Connect with a personal access token" }),
  ).toBeFocused();
  await fill(page);
  await expect(page).toHaveURL(/step=scope/);
  await expect(
    page.getByRole("heading", {
      name: /Connected with a personal access token · Organization kestrel-co/,
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Which repos does Commission FY27 use?" }),
  ).toBeVisible();
  await expect(page.getByText("kestrel-co / Comp Platform")).toBeVisible();
  expect(sent).toContain('{"organization":"kestrel-co"}');
  expect(sent).toContain('{"pat":"pat-s3cret"}');
});

test("Back to Microsoft sign-in returns to the sign-in", async ({ page }) => {
  await mockApi(page, api([]));
  await page.goto(TOKEN);
  await page.getByRole("link", { name: "Back to Microsoft sign-in" }).click();
  await expect(page.getByRole("heading", { name: "Sign in with Microsoft" })).toBeFocused();
});

// The app is light only (DESIGN.md): a dark system setting must change nothing.
test.describe("with the system set to dark", () => {
  test.use({ colorScheme: "dark" });
  for (const shot of SHOTS.filter((s) =>
    ["az-signin", "az-token-form", "az-token-refused", "az-pat-row"].includes(s.name),
  )) {
    test(`${shot.name} stays light`, async ({ page }) => {
      await mockApi(page, shot.api);
      if (shot.before) await shot.before(page);
      await page.goto(shot.url);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      if (shot.act) await shot.act(page);
      const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      expect(bg).not.toBe("rgb(0, 0, 0)");
      const dir = process.env.SHOTS_DIR;
      if (dir) await page.screenshot({ path: `${dir}/${shot.name}-dark.png`, fullPage: true });
    });
  }
});

// ADR 0019 §11: the whole token path by keyboard alone, the token write-only (a
// password field, never in the URL or the page's text), and a refusal keeping both fields.
test("the token path works by keyboard alone and the token never shows", async ({ page }) => {
  await mockApi(page, api([]));
  let posts = 0;
  await page.route(CREDENTIALS, async (route) => {
    posts += 1;
    if (posts === 1) {
      await route.fulfill({
        status: 422,
        json: { type: "credentials_refused", reason: "auth_refused", privileges: [], errors: [] },
      });
      return;
    }
    await page.route("**/api/projects/*/connections", (r) => r.fulfill({ json: [AZ_FRESH] }));
    await route.fulfill({ json: AZ_FRESH });
  });
  await page.goto(SIGNIN);
  const link = page.getByRole("link", { name: "Use a personal access token instead" });
  await expect(link).toBeVisible();
  await link.focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Connect with a personal access token" }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Organization")).toBeFocused();
  await page.keyboard.type("kestrel-co");
  await page.keyboard.press("Tab");
  const token = page.getByLabel("Personal access token");
  await expect(token).toBeFocused();
  await expect(token).toHaveAttribute("type", "password");
  await page.keyboard.type("pat-s3cret");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Azure DevOps refused this token.")).toBeVisible();
  await expect(page.getByLabel("Organization")).toHaveValue("kestrel-co");
  await expect(token).toHaveValue("pat-s3cret");
  expect(page.url()).not.toContain("pat-s3cret");
  await expect(page.locator("body")).not.toContainText("pat-s3cret");
  await page.getByRole("button", { name: "Save and test" }).press("Enter");
  await expect(page).toHaveURL(/step=scope/);
  expect(page.url()).not.toContain("pat-s3cret");
  await expect(page.locator("body")).not.toContainText("pat-s3cret");
  expect(posts).toBe(2);
});
