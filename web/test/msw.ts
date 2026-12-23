// MSW for the Vitest suites (PRD 12 §9): the API served from test/fixtures.ts. Importing this starts the
// server for that file; `serve(api)` swaps in a test's own world. Unhandled requests fail the test.
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll } from "vitest";
import { approveReply, approveWorld } from "./approve-api";
import { contractReply, contractWorld, type ContractWorld } from "./contract-api";
import { crReply, crWorld, type CrWorld } from "./cr-api";
import { HELD } from "./cr-cancel-api";
import { simReply, simWorld, type SimWorld } from "./simulate-api";
import {
  BUSINESS_USERS,
  CONNECTION,
  DEPARTMENTS,
  INTEGRATIONS,
  ORG,
  PEOPLE,
  PROJECTS,
  statusFor,
  type Api,
} from "./fixtures";
import { peopleReply } from "./people-api";
import { HOLD as KB_HOLD, kbReply, type KbWorld } from "./kb-api";
import { ticketsReply } from "./cr-tickets-api";

/** The change-request routes, from a CR-1042 world (test/cr-api.ts); anything else falls through. */
function crHandler(world: CrWorld) {
  return http.all("/api/*", async ({ request }) => {
    const { pathname: path, search: query } = new URL(request.url);
    const body: unknown =
      request.method === "GET"
        ? null
        : await request
            .clone()
            .json()
            .catch(() => null); // a clone: later handlers may read it
    const reply = crReply(world, { method: request.method, path, body, query });
    if (!reply) return undefined;
    if (reply.status === 0) return HttpResponse.error(); // the network failed
    if (reply.status === HELD) return new Promise<never>(() => undefined); // never answers
    return reply.body === undefined
      ? new HttpResponse(null, { status: reply.status })
      : HttpResponse.json(reply.body, { status: reply.status });
  });
}

/** The people routes (ADR 0014 §6), over copies of the fixtures, so a test's writes never leak
 * into the next one. */
function peopleHandler(api: Api) {
  const world = {
    departments: [...(api.departments ?? DEPARTMENTS)],
    users:
      api.businessUsers === "fail"
        ? ("fail" as const)
        : structuredClone(api.businessUsers ?? BUSINESS_USERS),
  };
  return http.all("/api/*", async ({ request }) => {
    const path = new URL(request.url).pathname;
    const body: unknown = await request
      .clone()
      .json()
      .catch(() => null);
    const reply = peopleReply(world, { method: request.method, path, body });
    if (!reply) return undefined;
    return reply.body === undefined
      ? new HttpResponse(null, { status: reply.status })
      : HttpResponse.json(reply.body as object, { status: reply.status });
  });
}

/** The server makes the slug from the name (ADR 0014), and refuses a name the org has. */
const newProjectHandler = (api: Api) =>
  http.post("/api/projects", async ({ request }) => {
    const body = (await request.json()) as { name: string };
    const taken = (api.projects ?? PROJECTS).find(
      (p) => p.name.trim().toLowerCase() === body.name.trim().toLowerCase(),
    );
    if (taken) {
      return HttpResponse.json(
        { detail: `There's already a project called ${taken.name}` },
        { status: 409 },
      );
    }
    const slug = body.name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "");
    return HttpResponse.json({ id: "prj_new", slug, ...body });
  });

/** Rename (`project_patch`): 409 for a name another project has (any case); the slug stays. Later
 * reads list the new name. */
function renameProjectHandler(projects: typeof PROJECTS) {
  return http.patch("/api/projects/:pid", async ({ params, request }) => {
    const { name } = (await request.json()) as { name: string };
    const taken = projects.find(
      (p) => p.id !== params.pid && p.name.trim().toLowerCase() === name.trim().toLowerCase(),
    );
    if (taken) {
      return HttpResponse.json(
        { detail: `There's already a project called ${taken.name}` },
        { status: 409 },
      );
    }
    const project = projects.find((p) => p.id === params.pid);
    if (!project) return notFound("No such project");
    project.name = name;
    return HttpResponse.json(project);
  });
}

const notFound = (detail: string) => HttpResponse.json({ detail }, { status: 404 });

function handlers(api: Api) {
  // "Ask an admin to reconnect" is recorded, as the API would: later reads carry who asked and when.
  let asked: { by: string; at: string } | null = null;
  const stored = api.connections ?? [CONNECTION];
  const read = () =>
    stored.map((c) =>
      asked && c.health === "needs_reconnect" ? { ...c, reconnect_request: asked } : c,
    );
  const org = api.org === undefined ? ORG : api.org;
  const projects = structuredClone(api.projects ?? PROJECTS); // a rename never leaks into the next test
  return [
    peopleHandler(api),
    crHandler(crWorld({ user: statusFor(api).user ?? "sofia.lindqvist" })),
    http.get("/api/auth/status", () => HttpResponse.json(statusFor(api))),
    http.get("/api/org", () => (org ? HttpResponse.json(org) : notFound("No organisation yet."))),
    http.put("/api/org", () =>
      api.orgPut
        ? HttpResponse.json({ detail: "The database is unavailable." }, { status: api.orgPut })
        : HttpResponse.json(ORG),
    ),
    http.put("/api/org/logo", () => new HttpResponse(null, { status: 204 })),
    http.get("/api/people", () => HttpResponse.json(api.people ?? PEOPLE)),
    http.patch("/api/people/:id", async ({ params, request }) => {
      const person = (api.people ?? PEOPLE).find((p) => p.id === params.id);
      return HttpResponse.json({ ...person, ...((await request.json()) as object) });
    }),
    http.get("/api/projects", () => HttpResponse.json(projects)),
    newProjectHandler(api),
    renameProjectHandler(projects),
    http.get("/api/integrations", () =>
      api.integrations === "fail"
        ? HttpResponse.json({ detail: "The plugin registry is unavailable." }, { status: 503 })
        : HttpResponse.json(api.integrations ?? INTEGRATIONS),
    ),
    http.get("/api/projects/:pid/connections", () => HttpResponse.json(read())),
    http.get("/api/projects/:pid/connections/:id/held", () => HttpResponse.json(api.held ?? [])),
    http.get("/api/projects/:pid/tickets", () => {
      const { status, body } = ticketsReply(api.tickets);
      return HttpResponse.json(body as object, { status });
    }),
    http.get("/api/projects/:pid/connections/:id/tables", () =>
      HttpResponse.json(api.tables ?? []),
    ),
    http.post("/api/projects/:pid/connections/:id/reconnect-request", () => {
      asked = { by: statusFor(api).user ?? "", at: new Date().toISOString() };
      return new HttpResponse(null, { status: 204 });
    }),
    http.post("/api/projects/:pid/integrations/:plugin/connect", () =>
      HttpResponse.json({ redirect_url: "https://github.com/login/oauth/authorize?state=s" }),
    ),
    http.post("/api/projects/:pid/connections/:id/refresh", ({ params }) =>
      HttpResponse.json(read().find((c) => c.id === params.id)),
    ),
    http.post("/api/projects/:pid/connections/:id/sync", async ({ request }) =>
      HttpResponse.json(
        { queued: ((await request.json()) as { refs: string[] }).refs, already: [] },
        { status: 202 },
      ),
    ),
    http.put("/api/projects/:pid/connections/:id", async ({ params, request }) =>
      HttpResponse.json({
        ...read().find((c) => c.id === params.id),
        ...((await request.json()) as object),
      }),
    ),
    http.delete(
      "/api/projects/:pid/connections/:id",
      () => new HttpResponse(null, { status: 204 }),
    ),
    http.post("/api/client-logs", () => new HttpResponse(null, { status: 204 })),
    // Follow-up notices (ADR 0015 §13): none by default; seen, dismiss and restore are 204.
    http.get("/api/notices", () => HttpResponse.json(api.notices ?? [])),
    http.post("/api/notices/*", () => new HttpResponse(null, { status: 204 })),
    // Last: a request every handler above let fall through (the worlds' `http.all` handlers match
    // every path, so `onUnhandledFrame` never fires) fails as a network error, never reaching a
    // server on :3000, whose 401 would clear the query cache mid-test.
    http.all("*", () => HttpResponse.error()),
  ];
}

export const server = setupServer(...handlers({}));

/** Serve a CR-1042 world for the rest of the test, signed in as its user; returns it to inspect. */
export function serveCr(over: Partial<CrWorld> = {}): CrWorld {
  const world = crWorld(over);
  server.resetHandlers(crHandler(world), ...handlers({ status: { user: world.user } }));
  return world;
}

/** Serve CR-1061's Contract page world for the rest of the test, signed in as its user. */
export function serveContract(over: Partial<ContractWorld> = {}): ContractWorld {
  const world = contractWorld(over);
  const contractHandler = http.all("/api/crs/*", async ({ request }) => {
    const body: unknown = request.method === "GET" ? null : await request.json().catch(() => null);
    const reply = contractReply(world, {
      method: request.method,
      path: new URL(request.url).pathname,
      body,
    });
    return reply
      ? HttpResponse.json(reply.body as Record<string, unknown>, { status: reply.status })
      : undefined;
  });
  server.resetHandlers(contractHandler, ...handlers({ status: { user: world.user } }));
  return world;
}

/** Serve CR-1061's generic Simulate world for the rest of the test, signed in as its user. */
export function serveSim(over: Partial<SimWorld> = {}): SimWorld {
  const world = simWorld(over);
  const simHandler = http.all("/api/crs/*", async ({ request }) => {
    const body: unknown = request.method === "GET" ? null : await request.json().catch(() => null);
    const reply = simReply(world, {
      method: request.method,
      path: new URL(request.url).pathname,
      query: new URL(request.url).search,
      body,
    });
    return reply ? HttpResponse.json(reply.body as object, { status: reply.status }) : undefined;
  });
  server.resetHandlers(simHandler, ...handlers({ status: { user: world.user } }));
  return world;
}

/** CR-1061's whole CR page on its Simulate tab: the generic world, with the approve card's routes
 * (/behaviour, /approve, the examples) around it. */
export function serveSimPage(over: Partial<SimWorld> = {}): SimWorld {
  const world = serveSim(over);
  const a = approveWorld();
  server.use(
    http.all("/api/*", async ({ request }) => {
      const body: unknown =
        request.method === "GET" ? null : await request.json().catch(() => null);
      const reply = approveReply(world, a, {
        method: request.method,
        path: new URL(request.url).pathname,
        query: new URL(request.url).search,
        body,
      });
      return reply ? HttpResponse.json(reply.body as object, { status: reply.status }) : undefined;
    }),
  );
  return world;
}

/** Serve a test's own world for the rest of the test. */
export function serve(api: Api): void {
  server.resetHandlers(...handlers(api));
}

beforeAll(() => {
  server.listen({ onUnhandledFrame: "error" });
});
afterEach(() => {
  server.resetHandlers(...handlers({}));
});
afterAll(() => {
  server.close();
});

/** The Knowledge base's routes (test/kb-api.ts) in front of the shared ones; returns the world, so a
 * test can read what was sent. */
export function serveKb(world: KbWorld = {}): KbWorld {
  world.sent ??= [];
  server.use(
    http.all("/api/*", async ({ request }) => {
      const url = new URL(request.url);
      const body: unknown =
        request.method === "GET"
          ? null
          : await request
              .clone()
              .json()
              .catch(() => null);
      const reply = kbReply(world, {
        method: request.method,
        path: url.pathname,
        search: url.searchParams,
        body,
      });
      if (!reply) return undefined;
      if (reply.status === KB_HOLD) return new Promise<never>(() => undefined);
      return HttpResponse.json(reply.body as object, { status: reply.status });
    }),
  );
  return world;
}
