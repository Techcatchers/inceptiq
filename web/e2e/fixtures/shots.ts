// The shot runner the screen specs share: each state at 1440, 880 (55rem, the tablet breakpoint) and
// 390 (PRD 12 §13's three widths), checked with axe at 0 violations (WCAG 2.0–2.2 A and AA) and, on
// the phone, for horizontal overflow. Set SHOTS_DIR to also save a full-page screenshot of every state.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { mockApi, type Api } from "./app-screens";

export interface Shot {
  name: string;
  url: string;
  api?: Api;
  /** A heading (or other text) that shows the state has rendered. */
  ready: string | RegExp;
  act?: (page: Page) => Promise<void>;
  /** Routes of the spec's own, after the shared ones and before the page loads. */
  before?: (page: Page) => Promise<void>;
}

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

/** Every finite animation and transition done (a fade-in, a list's enter), so axe measures the
 * colours people see; spinners repeat forever and paused ones never finish, so both are left alone,
 * and the wait is capped. Axe mid-fade read rows at part opacity as low contrast (archive-elsewhere
 * and rename-project, 20 Nov). */
async function settled(page: Page): Promise<void> {
  await page.evaluate(async () => {
    const running = document
      .getAnimations()
      .filter(
        (a) => a.playState === "running" && a.effect?.getComputedTiming().iterations !== Infinity,
      );
    const done = Promise.all(running.map((a) => a.finished.catch(() => undefined)));
    // A cap: a long one (a toast's 7 s) never holds the check.
    await Promise.race([done, new Promise((resolve) => setTimeout(resolve, 3000))]);
  });
}

export async function noAxeViolations(page: Page): Promise<void> {
  await settled(page);
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    // React Aria's live announcer: after a pending button is gone, its "busy" message (a role=img
    // labelled by that button) stays for about 7 s. The library's node, not our markup.
    .exclude("[data-live-announcer]")
    .analyze();
  expect(
    violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`),
  ).toEqual([]);
}

export function runShots(shots: Shot[]): void {
  for (const shot of shots) {
    for (const size of WIDTHS) {
      test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
        await page.setViewportSize({ width: size.width, height: size.height });
        await mockApi(page, shot.api);
        if (shot.before) await shot.before(page);
        await page.goto(shot.url);
        await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
        if (shot.act) await shot.act(page);
        await noAxeViolations(page);
        if (size.width < 400) {
          const overflows = await page.evaluate(
            () => document.documentElement.scrollWidth > window.innerWidth,
          );
          expect(overflows, `${shot.url} overflows horizontally at ${size.label}`).toBe(false);
        }
        const dir = process.env.SHOTS_DIR;
        if (dir)
          await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
      });
    }
  }
}

/** Press Tab until `target` has focus, or give up after `max` presses. */
export async function tabTo(page: Page, target: ReturnType<Page["getByRole"]>, max: number) {
  await expect(target).toBeVisible();
  for (let i = 0; i < max && !(await target.evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press("Tab");
  }
  await expect(target).toBeFocused();
}

/** The vendor's sign-in, as a stand-in page: the test sees the browser arrive there. */
export async function serveVendor(page: Page): Promise<void> {
  await page.route("https://vendor.example/**", (route) =>
    route.fulfill({
      contentType: "text/html",
      body: "<title>Vendor sign-in</title><h1>Vendor</h1>",
    }),
  );
}
