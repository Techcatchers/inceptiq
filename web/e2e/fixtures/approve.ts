// CR-1061 on the CR page's Simulate tab, with its approve card (test/approve-api.ts), on top of the
// generic Simulate world's mocks (./simulate.ts), so the spec runs against `next dev` alone (PRD 12 §9).
import type { Page } from "@playwright/test";
import { approveReply, approveWorld, type ApproveWorld } from "../../test/approve-api";
import { mockSimulate, simWorld, type SimWorld } from "./simulate";

export { approveWorld, simWorld, type ApproveWorld, type SimWorld };

export async function mockApprove(page: Page, sim: SimWorld, a: ApproveWorld): Promise<void> {
  await mockSimulate(page, sim);
  // Registered last, so it's asked first; anything it doesn't know falls back to the rest.
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const reply = approveReply(sim, a, {
      method: request.method(),
      path: new URL(request.url()).pathname,
      query: new URL(request.url()).search,
      body: request.postDataJSON() as unknown,
    });
    if (!reply) return route.fallback();
    return route.fulfill({
      status: reply.status,
      contentType: "application/json",
      body: JSON.stringify(reply.body),
    });
  });
}
