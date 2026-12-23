// Serves the Knowledge base's routes (ADR 0017 §2) to Playwright from test/kb-api.ts, after the shared
// mockApi (later routes win); anything else falls back to it.
import type { Page } from "@playwright/test";
import { HOLD, kbReply, type KbWorld } from "../../test/kb-api";

export type { KbWorld };

export async function mockKb(page: Page, world: KbWorld = {}): Promise<void> {
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const reply = kbReply(world, {
      method: request.method(),
      path: url.pathname,
      search: url.searchParams,
      body: request.postData() ? request.postDataJSON() : null,
    });
    if (!reply) return route.fallback();
    if (reply.status === HOLD) return new Promise<void>(() => undefined);
    return route.fulfill({
      status: reply.status,
      contentType: "application/json",
      body: JSON.stringify(reply.body),
    });
  });
}
