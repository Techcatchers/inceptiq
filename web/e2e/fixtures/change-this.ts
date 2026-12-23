// Change this's mocked routes (ADR 0015; the approved change-this design, screens 1 to 12):
// the CR-1042 world (fixtures/requests.ts) served as any CR id, with that CR's lineage fields, For you
// cards and Impact patched in, and Home's create recorded and answered as the test asks.
import type { Page } from "@playwright/test";
import { crReply } from "../../test/cr-api";
import { crWorld, mockRequests, type CrWorld } from "./requests";
import { AREA_VIEWS } from "../../test/cr1042-areas";
import { impactOut } from "../../test/cr1042-impact";
import type { S } from "../../test/fixtures";

export interface Lineage {
  /** The CR the page opens; served from the CR-1042 world under this id. */
  id?: string;
  user?: string;
  cr?: Partial<S["CrOut"]>;
  cards?: S["ForYou"]["cards"];
  /** For you's `acting_as` with `cards`: "requirement owner" unless set (a department's name). */
  actingAs?: string;
  signed?: S["SignedOut"][];
  /** What create_cr answers: 202, or a problem body (`detail`, and `type`, `reason`, `cr`). */
  create?: { status: number; problem?: Record<string, string> };
}

export interface Served {
  world: CrWorld;
  /** Bodies posted to create_cr, in order. */
  created: S["CrIn"][];
  /** Paths posted to under the CR (Run again's re-run). */
  posted: string[];
}

export async function mockLineage(page: Page, o: Lineage = {}): Promise<Served> {
  const id = o.id ?? "CR-1042";
  const world = crWorld({
    stage: "approved",
    contractVersion: 2,
    user: o.user ?? "sofia.lindqvist",
  });
  const served: Served = { world, created: [], posted: [] };
  await mockRequests(page, world);
  await page.route(/\/api\/projects\/[^/]+\/crs$/, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    served.created.push(route.request().postDataJSON() as S["CrIn"]);
    const c = o.create ?? { status: 202 };
    await route.fulfill({
      status: c.status,
      json: c.status === 202 ? { id: "CR-1061", status: "received" } : c.problem,
    });
  });
  await page.route(new RegExp(`/api/crs/${id}(/[^?]*)?(\\?.*)?$`), async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const rest = url.pathname.slice(`/api/crs/${id}`.length);
    if (request.method() === "POST") {
      served.posted.push(rest);
      return route.fulfill({ status: 202, json: {} });
    }
    if (rest === "/for-you" && o.cards)
      return route.fulfill({
        json: { acting_as: o.actingAs ?? "requirement owner", cards: o.cards },
      });
    if (rest === "/impact")
      return route.fulfill({
        json: { ...impactOut("done"), ...AREA_VIEWS.areas, signed: o.signed ?? [] },
      });
    const reply = crReply(world, {
      method: request.method(),
      path: `/api/crs/CR-1042${rest}`,
      query: url.search,
      body: null,
    });
    if (!reply) return route.fallback();
    const body = rest === "" ? { ...(reply.body as S["CrOut"]), id, ...o.cr } : reply.body;
    return route.fulfill({ status: reply.status, json: body });
  });
  return served;
}
