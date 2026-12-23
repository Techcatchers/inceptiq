// The CR and Contract pages on one axis: the header and the tab bar stay at the
// 52rem measure on every tab and never move; only a data tab's cards widen, to 72rem (the shell inset
// by space-16 each side). Simulate's failed state with no results keeps the measure; with stale results
// it's wide. At 1440, 880 and 390,
// every screen's header and tab bar have the same x and width, every body is centred to ±1px, nothing
// overflows and axe finds 0 violations. SHOTS_DIR saves a full-page screenshot at 1440, 880 and 390.
import { expect, test, type Page } from "@playwright/test";
import { approveWorld, mockApprove, simWorld } from "./fixtures/approve";
import { contractWorld, mockContract } from "./fixtures/contract";
import { crWorld, mockRequests } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const REM = 16;
const MEASURE = 52 * REM;
const SHELL = 72 * REM; // a data tab's content; the frame adds its gutters
const REFUSALS = [
  "The record definition cites decision D3, which the request never made.",
  "Param rate_bp is given twice, with different values.",
  // One long token, so the phone shows it wraps instead of scrolling sideways.
  "record_schema.fields[3].name=customer_loyalty_tier_since_first_paid_order_without_returns_or_credits isn't a field the request names.",
];

interface Screen {
  name: string;
  url: string;
  mock: (page: Page) => Promise<void>;
  ready: string | RegExp;
  /** The body's width at 1440, in px. */
  body: number;
}

const SCREENS: Screen[] = [
  {
    name: "cr-foryou",
    url: "/requests/?cr=CR-1042&tab=foryou",
    mock: (page) => mockRequests(page, crWorld()),
    ready: "Waiting on 1 person",
    body: MEASURE,
  },
  {
    name: "cr-simulate",
    url: "/requests/?cr=CR-1061&tab=simulate",
    mock: (page) => mockApprove(page, simWorld(), approveWorld()),
    ready: /^PROTOLAB ran 3 times/,
    body: SHELL,
  },
  {
    // A fresh load of a failed run: the last ok results come back by `last_ok_id`, chipped Stale, wide;
    // an admin sees why the frame was refused.
    name: "cr-simulate-stale",
    url: "/requests/?cr=CR-1061&tab=simulate",
    mock: (page) =>
      mockApprove(page, simWorld({ state: "refused-frame", refusals: REFUSALS }), approveWorld()),
    ready: /^Stale ·/,
    body: SHELL,
  },
  {
    // A failed run when none ever finished: the banner and the approve card keep the measure.
    name: "cr-simulate-failed",
    url: "/requests/?cr=CR-1061&tab=simulate",
    mock: (page) => mockApprove(page, simWorld({ state: "error", everOk: false }), approveWorld()),
    ready: /^PROTOLAB's run didn't finish/,
    body: MEASURE,
  },
  {
    name: "contract-overview",
    url: "/requests/contract/?cr=CR-1061",
    mock: (page) => mockContract(page, contractWorld()),
    ready: "Sign v1 for Finance",
    body: SHELL,
  },
  {
    name: "contract-decisions",
    url: "/requests/contract/?cr=CR-1061&tab=decisions",
    mock: (page) => mockContract(page, contractWorld()),
    ready: "A returned order doesn't count",
    body: MEASURE,
  },
];

const SIZES = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

/** The page's `<header>` (inside `main`, so not the top bar), the tab bar, and the tab panel's first
 * laid-out child (a `display: contents` wrapper stands for its children). */
async function boxes(page: Page) {
  return page.evaluate(() => {
    const laidOut = (el: Element): Element | undefined => {
      if (getComputedStyle(el).display === "contents") return [...el.children].find(laidOut);
      // A live region (sr-only, absolutely placed) may come before the first card.
      const shown = getComputedStyle(el).position !== "absolute";
      return shown && el.getBoundingClientRect().height > 0 ? el : undefined;
    };
    const panel = document.querySelector('[role="tabpanel"]');
    const body = [...(panel?.children ?? [])].map(laidOut).find(Boolean);
    const box = (el: Element | null | undefined) => {
      const r = el?.getBoundingClientRect();
      return r && { left: r.left, width: r.width };
    };
    return {
      header: box(document.querySelector("main header")),
      bar: box(document.querySelector('[data-slot="tabs-list-container"]')),
      body: box(body),
      viewport: document.documentElement.clientWidth,
    };
  });
}

for (const size of SIZES) {
  test(`at ${size.label}: the header and tab bar never move, every body centred, 0 axe`, async ({
    page,
  }) => {
    test.slow(); // six screens, each with axe, in one page
    await page.setViewportSize({ width: size.width, height: size.height });
    const frames: Record<string, unknown> = {};
    for (const screen of SCREENS) {
      await page.unrouteAll({ behavior: "ignoreErrors" });
      await screen.mock(page);
      await page.goto(screen.url);
      await expect(page.getByText(screen.ready).filter({ visible: true }).first()).toBeVisible();
      await noAxeViolations(page);
      const overflows = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(overflows, `${screen.name} overflows horizontally`).toBe(false);
      const { header, bar, body, viewport } = await boxes(page);
      expect(header && bar && body, `${screen.name} has a header, tab bar and body`).toBeTruthy();
      if (!header || !bar || !body) continue;
      const centre = (b: { left: number; width: number }) => b.left + b.width / 2;
      for (const b of [header, body])
        expect(Math.abs(centre(b) - viewport / 2), screen.name).toBeLessThanOrEqual(1);
      if (size.width === 1440) {
        expect(header.width, `${screen.name}'s header`).toBeCloseTo(MEASURE, 0);
        expect(body.width, `${screen.name}'s body`).toBeCloseTo(screen.body, 0);
      }
      frames[screen.name] = { header, bar };
      const dir = process.env.SHOTS_DIR;
      if (dir && size.width !== 880)
        await page.screenshot({ path: `${dir}/${screen.name}-${size.label}.png`, fullPage: true });
    }
    // Identical on every tab: the header's and the tab bar's x and width.
    const first = Object.values(frames)[0];
    for (const [name, frame] of Object.entries(frames)) expect(frame, name).toEqual(first);
  });
}
