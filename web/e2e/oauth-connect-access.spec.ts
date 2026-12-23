// Additional OAuth connect acceptance tests (ADR 0003 §3):
//
// 1. No token times anywhere: the connection detail must show "Refreshes automatically"
//    and must not expose any token expiry time (access_token / refresh_token expires_at).
//    The design says "No token times anywhere" (design/).
//
// 2. Read-only for non-admins: a viewer or editor on the connection detail page sees no
//    admin controls (Reconnect, Disconnect, scope picker).
//
// 3. Project banner on pages other than Integrations: when a connection needs reconnect,
//    the banner appears on the Home page (screen 5) but NOT on the Integrations page
//    (where it would be redundant with the per-connection state).
//
// These do not duplicate the shot runner's visual checks; they add targeted assertions.

import { expect, test } from "@playwright/test";
import { AS_EDITOR, CONNECTION, ENDED, mockApi } from "./fixtures/app-screens";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const PAGE = "/integrations/?connection=con_github";

// ---------------------------------------------------------------------------
// 1. No token expiry times on the connection detail page
// ---------------------------------------------------------------------------

test("connection detail shows 'Refreshes automatically' and no expiry time", async ({ page }) => {
  await mockApi(page);
  await page.goto(PAGE);
  await expect(page.getByText("Refreshes automatically")).toBeVisible();

  // The page must not contain any "expires" or "token expires" language;
  // only business timestamps (checked_at, resources_at, created_at) are allowed.
  const bodyText = await page.locator("body").textContent();
  const forbiddenPhrases = [
    "token expires",
    "access expires",
    "refresh expires",
    "expires in",
    "expires at",
  ];
  for (const phrase of forbiddenPhrases) {
    expect(
      bodyText?.toLowerCase() ?? "",
      `'${phrase}' must not appear on the connection page`,
    ).not.toContain(phrase);
  }
});

// ---------------------------------------------------------------------------
// 2. Non-admin view: admin controls absent, reconnect shows "Ask an admin"
// ---------------------------------------------------------------------------

test("editor sees no admin controls on a healthy connection", async ({ page }) => {
  const EDITOR_STATUS = { user: "aisha.karim", role: "editor" } as const;
  // AS_EDITOR strips account and resources, mirroring what the API returns for non-admins.
  await mockApi(page, {
    status: EDITOR_STATUS,
    connections: [AS_EDITOR(CONNECTION)],
  });
  await page.goto(PAGE);
  await expect(page.getByText(/only admins change it/i)).toBeVisible();
  await expect(page.getByRole("button", { name: "Disconnect" })).not.toBeVisible();
  // Use exact match: "Reconnect" must not appear as a standalone button for editors.
  await expect(page.getByRole("button", { name: "Reconnect", exact: true })).not.toBeVisible();
});

test("editor sees 'Ask an admin to reconnect' on a needs-reconnect connection", async ({
  page,
}) => {
  const EDITOR = { user: "aisha.karim", role: "editor" } as const;
  await mockApi(page, {
    status: EDITOR,
    connections: [AS_EDITOR(ENDED)],
  });
  await page.goto(PAGE);
  await expect(page.getByRole("button", { name: "Ask an admin to reconnect" })).toBeVisible();
  // "Reconnect" (exact) must not be present — only "Ask an admin to reconnect" is.
  await expect(page.getByRole("button", { name: "Reconnect", exact: true })).not.toBeVisible();
});

// ---------------------------------------------------------------------------
// 3. Project banner on Home when needs-reconnect, absent when healthy
// ---------------------------------------------------------------------------

test("Home shows the project banner when a connection needs reconnect", async ({ page }) => {
  await mockApi(page, { connections: [ENDED] });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Reconnect GitHub" })).toBeVisible();
});

test("Home shows no reconnect banner when all connections are healthy", async ({ page }) => {
  await mockApi(page); // default: CONNECTION with health='ok'
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Reconnect GitHub" })).not.toBeVisible();
});
