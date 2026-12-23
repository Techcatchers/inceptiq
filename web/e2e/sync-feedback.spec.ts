// The background reads after a connect (ADR 0002 §7): the Connected step while the models are read and
// once one failed, and the connection page with failed rows. Each state with axe at 0 violations at
// 1440, 880 and 390, and no overflow on the phone. SHOTS_DIR saves a screenshot of every state.
import { expect, test } from "@playwright/test";
import { ANAPLAN, CONNECTION } from "./fixtures/app-screens";
import { runShots, type Shot } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

type Status = "queued" | "running" | "ok" | "failed";
const PLAN = "KestrelSandbox/CompPlansandbox";
const FORECAST = "KestrelSandbox/Forecastsandbox";
const NOT_OPEN =
  "your Anaplan login can see this model but can't open it: ask its owner to add you, or pick another model";
const AT = "2026-11-14T15:05:00Z";

const read = (status: Status) =>
  status === "failed"
    ? { status, error: NOT_OPEN, reason: "model_not_open", finished_at: AT }
    : { status, finished_at: status === "ok" ? AT : null };

const anaplan = (plan: Status, forecast: Status) => ({
  ...ANAPLAN,
  enabled: true,
  health: "ok" as const,
  checked_at: AT,
  scope: { all: false, resources: [PLAN, FORECAST] },
  sync: { resources: { [PLAN]: read(plan), [FORECAST]: read(forecast) } },
});

const DONE = "/integrations/?connect=anaplan&step=done";
const PAGE = "/integrations/?connection=con_anaplan";

const SHOTS: Shot[] = [
  {
    name: "2-done-reading",
    url: DONE,
    api: { connections: [CONNECTION, anaplan("running", "queued")] },
    ready: "Reading models…",
  },
  {
    name: "2-done-read-failed",
    url: DONE,
    api: { connections: [CONNECTION, anaplan("ok", "failed")] },
    ready: "1 of 2 models couldn't be read",
    act: async (page) => {
      await expect(page.getByRole("main").getByRole("alert")).toHaveCount(1);
      await expect(page.getByRole("link", { name: "Change models" })).toBeVisible();
    },
  },
  {
    name: "4-anaplan-read-failed",
    url: PAGE,
    api: { connections: [CONNECTION, anaplan("failed", "failed")] },
    ready: "2 of 2 models couldn't be read",
    act: async (page) => {
      const rows = page.getByRole("list", { name: "models Commission FY27 uses" });
      await expect(rows.getByText(/^Your Anaplan login can see this model/)).toHaveCount(2);
    },
  },
  {
    name: "4-anaplan-read-one-failed",
    url: PAGE,
    api: { connections: [CONNECTION, anaplan("ok", "failed")] },
    ready: "1 of 2 models couldn't be read",
  },
  {
    name: "4-anaplan-reading-again",
    url: PAGE,
    api: { connections: [CONNECTION, anaplan("failed", "failed")] },
    ready: "2 of 2 models couldn't be read",
    act: async (page) => {
      // The worker has them now: later polls read them queued, so the state holds for axe.
      await page.route("**/api/projects/*/connections", (route) =>
        route.fulfill({ json: [CONNECTION, anaplan("queued", "queued")] }),
      );
      await page.getByRole("button", { name: "Try again" }).click();
      const rows = page.getByRole("list", { name: "models Commission FY27 uses" });
      await expect(rows.getByText("Reading…")).toHaveCount(2);
    },
  },
];

runShots(SHOTS);
