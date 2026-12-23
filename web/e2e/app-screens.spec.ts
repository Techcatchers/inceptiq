// The business-profile slice's screens (Home is in requests.spec.ts),
// each state checked with axe at 0 violations at desktop and phone widths, and for horizontal overflow
// on the phone. The API is served from synthetic fixtures. Integrations are in oauth-connect.spec.ts.
import { expect, test } from "@playwright/test";
import { at, d4, SOFIA } from "../test/cr1042";
import { PROJECTS, type S } from "../test/fixtures";
import { BUSINESS_USERS, mockApi } from "./fixtures/app-screens";
import { noAxeViolations, runShots, tabTo, type Shot } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

// The bell's feed: the tab's project only, one group per CR, newest first.
const asked = (cr: string, label: string, over: Partial<S["InboxItem"]> = {}): S["InboxItem"] => ({
  can_answer: true,
  cr_id: cr,
  project_id: "prj_comp",
  cr_title: "Pay 8% commission on closed deals, net of customer credits, from next quarter",
  cr_text: "",
  raised_by: SOFIA,
  raised_at: at("09:02"),
  question: { ...d4(null), id: `Q-${cr}-${label}`, label },
  ...over,
});
const INBOX = [
  asked("CR-1042", "D4"),
  asked("CR-1061", "D1", { cr_title: "Quarterly true-up for partner deals" }),
  asked("CR-1042", "D2", { can_answer: false }),
  asked("CR-2001", "D9", { project_id: "prj_other" }), // another project's: never shown
];

const SHOTS: Shot[] = [
  {
    name: "1-profile-first-run",
    url: "/settings/profile/",
    api: { org: null, projects: [] },
    ready: /No project yet\. People are added per project\./,
  },
  { name: "1-profile", url: "/settings/profile/", ready: "People in Commission FY27" },
  {
    name: "1-profile-only-you",
    url: "/settings/profile/",
    api: { businessUsers: BUSINESS_USERS.slice(0, 1) },
    ready: "Only you are in Commission FY27 so far.",
  },
  {
    name: "1-profile-people-failed",
    url: "/settings/profile/",
    api: { businessUsers: "fail" },
    ready: "Commission FY27's people didn't load",
  },
  {
    name: "1-profile-save-failed",
    url: "/settings/profile/",
    api: { orgPut: 503 },
    ready: "People in Commission FY27",
    act: async (page) => {
      await page.getByRole("button", { name: "Save", exact: true }).click();
      await expect(page.getByText(/The organisation wasn't saved/)).toBeVisible();
    },
  },
  {
    name: "1-profile-viewer",
    url: "/settings/profile/",
    api: { status: { user: "ola.nwosu", role: "viewer" } },
    ready: "Only admins edit the business profile",
    act: async (page) => {
      await expect(page.getByRole("button", { name: "Add a person" })).toHaveCount(0);
    },
  },
  {
    name: "2-frame-bell",
    url: "/integrations/",
    ready: "In Commission FY27",
    act: async (page) => {
      await page.getByRole("button", { name: "Updates in Commission FY27" }).click();
      await expect(page.getByText("Nothing waiting for you")).toBeVisible();
    },
  },
  {
    name: "2-frame-bell-grouped",
    url: "/integrations/",
    api: { inbox: INBOX },
    ready: "In Commission FY27",
    act: async (page) => {
      await page.getByRole("button", { name: "Updates in Commission FY27, 3 waiting" }).click();
      const feed = page.getByRole("dialog", { name: "Updates in Commission FY27, 3 waiting" });
      await expect(feed.getByRole("heading", { level: 3 })).toHaveText([
        /^CR-1042 Pay 8% commission/,
        "CR-1061 Quarterly true-up for partner deals",
      ]);
      await expect(feed.getByText("Read only ·")).toBeVisible();
      await expect(feed.getByText(/CR-2001/)).toHaveCount(0);
    },
  },
  {
    name: "2-frame-bell-choose",
    url: "/inbox/",
    api: {
      inbox: INBOX,
      projects: [...PROJECTS, { id: "prj_other", slug: "partner", name: "Partner commission" }],
    },
    ready: "Questions for you",
    act: async (page) => {
      await page.getByRole("button", { name: "Updates", exact: true }).click();
      await expect(page.getByText("Choose a project on Home to see its updates.")).toBeVisible();
      // The sheet fades in at 390; axe reads contrast mid-fade otherwise.
      await page.getByRole("dialog").evaluate((el) =>
        Promise.all(
          el.ownerDocument
            .getAnimations()
            .filter((a) => {
              const t = (a.effect as KeyframeEffect | null)?.target;
              return t?.contains(el) ?? false;
            })
            .map((a) => a.finished),
        ),
      );
      await expect(page.getByRole("link", { name: "Choose a project" })).toHaveAttribute(
        "href",
        "/?choose=project",
      );
    },
  },
];

runShots(SHOTS);

test("keyboard: Tab reaches Add a person on the profile", async ({ page }) => {
  await mockApi(page);
  await page.goto("/settings/profile/");
  await tabTo(page, page.getByRole("button", { name: "Add a person" }), 80);
});

test("a 500 from the auth status shows one error, with no retry to loop on", async ({ page }) => {
  await page.route("**/api/auth/status", (route) =>
    route.fulfill({ status: 500, contentType: "application/json", body: "{}" }),
  );
  await page.goto("/settings/profile/");
  // Next's route announcer is also role="alert"; match the gate's own.
  await expect(
    page.getByRole("alert").filter({ hasText: "Unable to verify the session." }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
  await noAxeViolations(page);
});
