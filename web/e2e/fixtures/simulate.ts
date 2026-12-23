// Serves CR-1061's generic Simulate API to Playwright from its world (test/simulate-api.ts), on top of
// mockApi's profile and people, so the simulate spec runs against `next dev` alone (PRD 12 §9). The
// mocks are typed from the generated schema and answer with the real routes' status codes.
import type { Page } from "@playwright/test";
import { PEOPLE } from "../../test/fixtures";
import { simReply, simWorld, type SimWorld } from "../../test/simulate-api";
import { mockApi } from "./app-screens";

export { simWorld, type SimWorld };

export async function mockSimulate(page: Page, world: SimWorld): Promise<void> {
  const person = PEOPLE.find((p) => p.login === world.user);
  await mockApi(page, {
    status: {
      user: world.user,
      role: person?.app_role ?? "editor",
    },
  });
  // Registered after mockApi, so it's asked first; anything it doesn't know falls back to mockApi.
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const reply = simReply(world, {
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
