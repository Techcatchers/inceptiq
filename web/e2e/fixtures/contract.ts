// Serves CR-1061's Contract page API to Playwright from its world (test/contract-api.ts), on top of
// mockApi's profile and people, so the contract spec runs against `next dev` alone (PRD 12 §9). The
// mocks are typed from the generated schema; the ADR 0012 §9 fields ContractOut doesn't carry yet ride
// along unless the world is `bare`.
import type { Page } from "@playwright/test";
import { contractReply, contractWorld, type ContractWorld } from "../../test/contract-api";
import { PEOPLE } from "../../test/fixtures";
import { mockApi } from "./app-screens";

export { contractWorld, type ContractWorld };

export async function mockContract(page: Page, world: ContractWorld): Promise<void> {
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
    const reply = contractReply(world, {
      method: request.method(),
      path: new URL(request.url()).pathname,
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
