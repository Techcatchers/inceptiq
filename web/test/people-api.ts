// The people routes (ADR 0014 §6) over an in-memory world, for MSW and Playwright alike: departments
// and a project's business users, answering like the API, its 409s included.
import { PEOPLE, type S } from "./fixtures";

type World = { departments: S["DepartmentOut"][]; users: S["BusinessUserOut"][] | "fail" };
type Reply = { status: number; body?: unknown } | null;
interface Body {
  name?: string;
  login?: string;
  departments?: { department_id: string; signs_off: boolean }[];
}

function departmentsReply(world: World, method: string, body: Body): Reply {
  if (method === "GET") return { status: 200, body: world.departments };
  const name = (body.name ?? "").trim();
  const taken = world.departments.find((d) => d.name.toLowerCase() === name.toLowerCase());
  if (taken) {
    const detail = `There's already a department called ${taken.name}`;
    return { status: 409, body: { detail, department_id: taken.id } };
  }
  const made = { id: `dep_new_${String(world.departments.length)}`, name };
  world.departments.push(made);
  return { status: 201, body: made };
}

function addUser(world: World, users: S["BusinessUserOut"][], body: Body): Reply {
  const login = (body.login ?? "").trim();
  if (users.some((u) => u.login.toLowerCase() === login.toLowerCase())) {
    return { status: 409, body: { detail: "They're already a business user of this project" } };
  }
  const known = PEOPLE.find((p) => p.login === login);
  const made: S["BusinessUserOut"] = {
    id: `bu_new_${String(users.length)}`,
    person: { id: known?.id ?? `per_new_${login}`, display_name: known?.display_name ?? login },
    login,
    app_role: known?.app_role ?? null,
    last_seen_at: known?.last_seen_at ?? null,
    departments: memberships(world, body),
  };
  users.push(made);
  return { status: 201, body: made };
}

const memberships = (world: World, body: Body) =>
  (body.departments ?? []).map((p) => ({
    department: world.departments.find((d) => d.id === p.department_id) ?? {
      id: p.department_id,
      name: "?",
    },
    signs_off: p.signs_off,
  }));

/** The people routes (ADR 0014 §6) over an in-memory world, shared by MSW and Playwright: answers
 * like the API's, including its 409s. Null for a path it doesn't serve. */
export function peopleReply(
  world: World,
  { method, path, body }: { method: string; path: string; body: unknown },
): Reply {
  const b = (body ?? {}) as Body;
  if (path === "/api/departments") return departmentsReply(world, method, b);
  const m = /^\/api\/projects\/[^/]+\/business-users(?:\/([^/]+))?$/.exec(path);
  if (!m) return null;
  const users = world.users;
  if (users === "fail") return { status: 503, body: { detail: "The database is unavailable." } };
  if (method === "GET") return { status: 200, body: users };
  if (method === "POST") return addUser(world, users, b);
  const at = users.findIndex((u) => u.id === m[1]);
  const found = users[at];
  if (!found) return { status: 404, body: { detail: "No such business user" } };
  if (method === "DELETE") {
    users.splice(at, 1);
    return { status: 204 };
  }
  found.departments = memberships(world, b);
  return { status: 200, body: found };
}
