// Serves /api/* to Playwright from the shared synthetic fixtures (test/fixtures.ts), so these specs run
// against `next dev` alone until the compose stack's seed covers the profile and the connections (PRD
// 12 §9). Connect answers with a vendor.example URL, which shots.ts serves as a stand-in page.
import type { Page, Route } from "@playwright/test";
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
} from "../../test/fixtures";
import { peopleReply } from "../../test/people-api";
import { ticketsReply } from "../../test/cr-tickets-api";

export {
  ANAPLAN,
  BUSINESS_USERS,
  AS_EDITOR,
  CONNECTION,
  DISP,
  ENDED,
  FRESH,
  HELD,
  INTEGRATIONS,
  JIRA,
  JIRA_FILTER,
  JIRA_INTEGRATION,
  JIRA_TWO_SITES,
  REQ,
} from "../../test/fixtures";
export type { Api };

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

type Handler = (route: Route, match: RegExpExecArray) => Promise<void>;

/** Serve /api/* from fixtures. Anything not listed answers 404, as an unknown route would. */
export async function mockApi(page: Page, api: Api = {}): Promise<void> {
  let asked: { by: string; at: string } | null = null;
  const stored = api.connections ?? [CONNECTION];
  const read = () =>
    stored.map((c) =>
      asked && c.health === "needs_reconnect" ? { ...c, reconnect_request: asked } : c,
    );
  const org = api.org === undefined ? ORG : api.org;
  const status = statusFor(api);
  const projects = structuredClone(api.projects ?? PROJECTS); // a rename never leaks across tests
  const world = {
    departments: [...(api.departments ?? DEPARTMENTS)],
    users:
      api.businessUsers === "fail"
        ? ("fail" as const)
        : structuredClone(api.businessUsers ?? BUSINESS_USERS),
  };
  const routes: [string, RegExp, Handler][] = [
    ["GET", /^\/api\/auth\/status$/, (r) => json(r, status)],
    [
      "GET",
      /^\/api\/org$/,
      (r) => (org ? json(r, org) : json(r, { detail: "No organisation yet." }, 404)),
    ],
    [
      "PUT",
      /^\/api\/org$/,
      (r) =>
        api.orgPut ? json(r, { detail: "The database is unavailable." }, api.orgPut) : json(r, ORG),
    ],
    ["GET", /^\/api\/people$/, (r) => json(r, api.people ?? PEOPLE)],
    [
      "PATCH",
      /^\/api\/people\/([^/]+)$/,
      (r, m) =>
        json(r, {
          ...(api.people ?? PEOPLE).find((p) => p.id === m[1]),
          ...(r.request().postDataJSON() as object),
        }),
    ],
    ["GET", /^\/api\/projects$/, (r) => json(r, projects)],
    [
      "POST",
      /^\/api\/projects$/,
      (r) => {
        const { name } = r.request().postDataJSON() as { name: string };
        const taken = projects.find((p) => p.name.toLowerCase() === name.trim().toLowerCase());
        if (taken)
          return json(r, { detail: `There's already a project called ${taken.name}` }, 409);
        const slug = name
          .trim()
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, "-")
          .replace(/^-|-$/g, "");
        const made = { id: `prj_${slug}`, slug, name: name.trim() };
        projects.push(made);
        return json(r, made, 201);
      },
    ],
    [
      "PATCH",
      /^\/api\/projects\/([^/]+)$/,
      (r, m) => {
        const { name } = r.request().postDataJSON() as { name: string };
        const taken = projects.find(
          (p) => p.id !== m[1] && p.name.toLowerCase() === name.trim().toLowerCase(),
        );
        if (taken)
          return json(r, { detail: `There's already a project called ${taken.name}` }, 409);
        const project = projects.find((p) => p.id === m[1]);
        if (!project) return json(r, { detail: "No such project" }, 404);
        project.name = name;
        return json(r, project);
      },
    ],
    [
      "GET",
      /^\/api\/integrations$/,
      (r) =>
        api.integrations === "fail"
          ? json(r, { detail: "The plugin registry is unavailable." }, 503)
          : json(r, api.integrations ?? INTEGRATIONS),
    ],
    ["GET", /^\/api\/projects\/[^/]+\/connections$/, (r) => json(r, read())],
    [
      "GET",
      /^\/api\/projects\/[^/]+\/tickets$/,
      (r) => {
        const { status, body } = ticketsReply(api.tickets);
        return json(r, body, status);
      },
    ],
    ["GET", /^\/api\/projects\/[^/]+\/connections\/[^/]+\/held$/, (r) => json(r, api.held ?? [])],
    [
      "GET",
      /^\/api\/projects\/[^/]+\/connections\/[^/]+\/tables$/,
      (r) => json(r, api.tables ?? []),
    ],
    [
      "POST",
      /^\/api\/projects\/[^/]+\/connections\/[^/]+\/reconnect-request$/,
      (r) => {
        asked = { by: status.user ?? "", at: new Date().toISOString() };
        return r.fulfill({ status: 204 });
      },
    ],
    [
      "POST",
      /^\/api\/projects\/[^/]+\/connections\/([^/]+)\/refresh$/,
      (r, m) =>
        json(
          r,
          read().find((c) => c.id === m[1]),
        ),
    ],
    [
      "POST",
      /^\/api\/projects\/[^/]+\/connections\/[^/]+\/sync$/,
      (r) => {
        const { refs } = r.request().postDataJSON() as { refs: string[] };
        return json(r, { queued: refs, already: [] }, 202);
      },
    ],
    [
      "PUT",
      /^\/api\/projects\/[^/]+\/connections\/([^/]+)$/,
      (r, m) => json(r, { ...read().find((c) => c.id === m[1]), enabled: true }),
    ],
    ["DELETE", /^\/api\/projects\/[^/]+\/connections\/[^/]+$/, (r) => r.fulfill({ status: 204 })],
    [
      "POST",
      /^\/api\/projects\/[^/]+\/integrations\/([^/]+)\/connect$/,
      (r, m) => json(r, { redirect_url: `https://vendor.example/${m[1] ?? ""}/authorize?state=s` }),
    ],
    ["POST", /^\/api\/client-logs$/, (r) => r.fulfill({ status: 204 })],
    [
      "GET",
      /^\/api\/inbox$/,
      (r) => {
        const pid = new URL(r.request().url()).searchParams.get("project_id");
        return json(
          r,
          (api.inbox ?? []).filter((i) => !pid || i.project_id === pid),
        );
      },
    ],
    [
      "GET",
      /^\/api\/notices$/,
      (r) => {
        const pid = new URL(r.request().url()).searchParams.get("project_id");
        return json(
          r,
          (api.notices ?? []).filter((n) => n.project_id === pid),
        );
      },
    ],
    ["POST", /^\/api\/notices\/.+$/, (r) => r.fulfill({ status: 204 })],
  ];
  await page.route("**/api/**", (route) => {
    const { pathname } = new URL(route.request().url());
    const request = route.request();
    const people = peopleReply(world, {
      method: request.method(),
      path: pathname,
      body: request.postData() ? request.postDataJSON() : null,
    });
    if (people) {
      return people.body === undefined
        ? route.fulfill({ status: people.status })
        : json(route, people.body, people.status);
    }
    for (const [method, pattern, handle] of routes) {
      const match = pattern.exec(pathname);
      if (match && method === route.request().method()) return handle(route, match);
    }
    return json(route, { detail: "Not Found" }, 404);
  });
}
