// LOGIQ 0.12.0's option lines, on
// For you's question card against mocked API routes (PRD 12 §9): each option says what picking it
// means under its answer, never "No figure for this one", at 1440, 880 and 390, with axe at 0
// violations and no overflow on the phone. The words are CR-1083's on the local stack. SHOTS_DIR saves
// a full-page screenshot.
import { expect, test } from "@playwright/test";
import { d4 } from "../test/cr1042";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

const option = (id: string, text: string, detail: string) => ({
  id,
  label: null,
  text,
  detail,
  consequence: null,
  priced: null,
});

const QUESTION = {
  ...d4(null),
  department: null,
  routing_reason: "no department for inceptiq.pseudocode_assertions.scope",
  text:
    "Contract generation already writes assertions for each system, in that app's own terms. Should" +
    " pseudocode assertions be added alongside these, replace them, or only cover systems that get" +
    " none today?",
  options: [
    option(
      "alongside",
      "Add pseudocode alongside the existing assertions",
      "Each assertion keeps its app-specific text and also gets a pseudocode version, shown and checked with it.",
    ),
    option(
      "instead",
      "Use pseudocode instead for every system",
      "The code and planning-model forms are replaced by one pseudocode form for all systems.",
    ),
    option(
      "gaps_only",
      "Only where no assertions are generated today",
      "Systems that get none, such as the database draft, get pseudocode assertions; others stay as they are.",
    ),
  ],
};

for (const size of WIDTHS) {
  test(`option lines at ${size.label}: each says what it means, 0 axe violations`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    await mockRequests(page, crWorld({ stage: "awaiting" }));
    await page.route("**/api/crs/CR-1042/for-you", (route) =>
      route.fulfill({
        contentType: "application/json",
        body: JSON.stringify({
          acting_as: "requirement owner",
          cards: [{ kind: "question", question: QUESTION }],
        }),
      }),
    );
    await page.goto("/requests/?cr=CR-1042");
    for (const o of QUESTION.options) await expect(page.getByText(o.detail)).toBeVisible();
    await expect(page.getByText(/No figure for this one/)).toHaveCount(0);
    await page.getByText(QUESTION.options[0]?.text ?? "", { exact: true }).click();
    await expect(page.getByRole("radio", { name: /^Add pseudocode alongside/ })).toBeChecked();
    await noAxeViolations(page);
    if (size.width < 400) {
      const overflows = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(overflows, "the option lines overflow horizontally at 390").toBe(false);
    }
    const dir = process.env.SHOTS_DIR;
    if (dir)
      await page.screenshot({ path: `${dir}/option-detail-${size.label}.png`, fullPage: true });
  });
}
