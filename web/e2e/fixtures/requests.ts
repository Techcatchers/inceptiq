// Serves the change-request API to Playwright from the CR-1042 world (test/cr-api.ts), on top of
// mockApi's profile and connections, so the CR specs run against `next dev` alone (PRD 12 §9). The
// backend's routes answer 501 until they are built; these mocks are typed from its schema.
import type { Page } from "@playwright/test";
import { crReply, crWorld, type CrWorld } from "../../test/cr-api";
import { HELD } from "../../test/cr-cancel-api";
import { PEOPLE } from "../../test/fixtures";
import { mockApi, type Api } from "./app-screens";

export { crWorld, type CrWorld };

/** Sign in as the world's user, and serve the CR routes from it; `api` overrides the rest. */
export async function mockRequests(page: Page, world: CrWorld, api: Api = {}): Promise<void> {
  const person = PEOPLE.find((p) => p.login === world.user);
  await mockApi(page, {
    ...api,
    status: {
      user: world.user,
      role: person?.app_role ?? "editor",
      ...api.status,
    },
  });
  // Registered after mockApi, so it's asked first; anything it doesn't know falls back to mockApi.
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const reply = crReply(world, {
      method: request.method(),
      path: new URL(request.url()).pathname,
      query: new URL(request.url()).search,
      body: request.postDataJSON() as unknown,
    });
    if (!reply) return route.fallback();
    if (reply.status === 0) return route.abort("internetdisconnected");
    if (reply.status === HELD) return; // never answers: the request stays pending
    return route.fulfill({
      status: reply.status,
      contentType: "application/json",
      body: reply.body === undefined ? "" : JSON.stringify(reply.body),
    });
  });
}
