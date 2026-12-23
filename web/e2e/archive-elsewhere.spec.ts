// Archive from another project: CR-1042 is in Commission FY27 while the tab's
// project is New project, so Requests' Archived (which follows the tab's project) wouldn't show it. The
// banner says where it went and links there; the click chooses Commission FY27 (the rule holds: the
// project changes only by the person's choice) and Requests opens on Archived with the CR listed.
// Against mocked API routes (PRD 12 §9), axe at 0.
import { expect, test } from "@playwright/test";
import { PROJECTS } from "../test/fixtures";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const NEW = { id: "prj_new", slug: "new-project", name: "New project" };

test("Archive in another project: the banner names it and its link lands on that project's Archived", async ({
  page,
}) => {
  const world = crWorld({ logiq: "understand" });
  await mockRequests(page, world, { projects: [...PROJECTS, NEW] });
  // The tab's project is New project; set once, so reloads keep what the page chose since.
  await page.addInitScript(
    (choice) => {
      if (!window.sessionStorage.getItem("iq_project"))
        window.sessionStorage.setItem("iq_project", choice);
    },
    JSON.stringify({ login: world.user, slug: NEW.slug, name: NEW.name }),
  );
  await page.goto("/requests/?cr=CR-1042");
  const bar = page.getByRole("group", { name: "Where CR-1042 is" });
  await bar.getByRole("button", { name: "More for CR-1042" }).click();
  await page.getByRole("menuitem", { name: "Archive request" }).click();
  await page
    .getByRole("dialog", { name: "Archive CR-1042?" })
    .getByRole("button", { name: "Archive" })
    .click();
  await expect(bar.getByRole("status")).toHaveText("Moved to Archived in Commission FY27");
  await expect(page.getByText(/Moved to Archived in Commission FY27\./)).toBeVisible();
  const link = page.getByRole("link", { name: "Open Commission FY27's Archived" });
  await expect(link).toBeVisible();
  await noAxeViolations(page);
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/archived-elsewhere-1440.png`, fullPage: true });
  await link.click();
  await expect(page).toHaveURL(/\/requests\/\?list=archived$/);
  await expect(page.getByRole("tab", { name: "Archived", selected: true })).toBeVisible();
  await expect(page.getByText("Project: Commission FY27")).toBeVisible();
  await expect(page.getByRole("link", { name: /Pay 8% commission/ })).toBeVisible();
  await expect(page.getByText("Archived by you · at Understand")).toBeVisible();
  // Unarchive says where it's back.
  await page.goto("/requests/?cr=CR-1042");
  await expect(page.getByRole("link", { name: /Open .*Archived/ })).toHaveCount(0);
  await bar.getByRole("button", { name: "Unarchive" }).click();
  await page
    .getByRole("dialog", { name: "Unarchive CR-1042?" })
    .getByRole("button", { name: "Unarchive" })
    .click();
  await expect(bar.getByRole("status")).toHaveText("Back in Commission FY27's requests");
});
