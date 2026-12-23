// The Conversation's NotReadMark (ADR 0011 §6) on CR-1042, against mocked API routes (PRD 12 §9):
// a REQ-7 comment from Jira that LOGIQ stored without re-reading, beside the other three states. Axe
// at 0 violations at 1440, 880 and 390 and no overflow on the phone. SHOTS_DIR saves a full-page screenshot.
import { expect, test } from "@playwright/test";
import { conversation } from "../test/cr1042-tabs";
import { JIRA_ENTRIES } from "../test/cr-jira-entries";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const NOT_READ = "not re-read: LOGIQ re-reads only while questions are open.";

for (const size of [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
]) {
  test(`a Jira reply LOGIQ didn't re-read at ${size.label}: marked, 0 axe violations`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await mockRequests(page, crWorld({ stage: "decided" }));
    // Registered last, so it answers the Conversation before the CR world does.
    await page.route("**/api/crs/CR-1042/conversation", (route) =>
      route.fulfill({ json: [...conversation(true), ...JIRA_ENTRIES] }),
    );
    await page.goto("/requests/?cr=CR-1042&tab=conversation");
    await expect(page.getByText(`From Jira · stored, ${NOT_READ}`, { exact: true })).toBeVisible();
    await expect(page.getByText(`Stored, ${NOT_READ}`, { exact: true })).toBeVisible();
    await expect(page.getByText("From Jira", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: /re-read|Reopen/i })).toHaveCount(0);
    await noAxeViolations(page);
    if (size.width < 400) {
      const overflows = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(overflows, `overflows horizontally at ${size.label}`).toBe(false);
    }
    const dir = process.env.SHOTS_DIR;
    if (dir)
      await page.screenshot({
        path: `${dir}/conversation-marks-${size.label}.png`,
        fullPage: true,
      });
  });
}
