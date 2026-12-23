// The business profile API (ADR 0002 §2, ADR 0014 §6): the org, its people, its projects, its
// departments and each project's business users. Shapes are validated with zod at the boundary;
// writes are admin-only on the backend, which is the real gate.
import { z } from "zod";
import { api, ApiError, apiSend, declared, type Schemas } from "@/lib/api/client";

const OrgSchema = declared<Schemas["Org"]>()(
  z.object({ id: z.string(), slug: z.string(), name: z.string(), has_logo: z.boolean() }),
);
export type Org = z.infer<typeof OrgSchema>;

const RoleSchema = z.enum(["admin", "editor", "viewer"]);

const PersonSchema = declared<Schemas["Person"]>()(
  z.object({
    id: z.string(),
    login: z.string(),
    display_name: z.string().nullish(),
    /** Null until their first sign-in (ADR 0014 §1). */
    app_role: RoleSchema.nullable(),
    /** Accounts in other systems, by plugin ("jira": the reporter's account ID). */
    identities: z.record(z.string(), z.string()).default({}),
    last_seen_at: z.string().nullish(),
  }),
);
export type Person = z.infer<typeof PersonSchema>;

const ProjectSchema = declared<Schemas["Project"]>()(
  z.object({
    id: z.string(),
    slug: z.string(),
    name: z.string(),
    /** Who created it, whom to ask about it; null where it wasn't recorded. */
    owner: z.object({ id: z.string(), login: z.string(), display_name: z.string() }).nullish(),
  }),
);
export type Project = z.infer<typeof ProjectSchema>;

const DepartmentSchema = declared<Schemas["DepartmentOut"]>()(
  z.object({ id: z.string(), name: z.string() }),
);
export type Department = z.infer<typeof DepartmentSchema>;

const BusinessUserSchema = declared<Schemas["BusinessUserOut"]>()(
  z.object({
    id: z.string(),
    person: z.object({ id: z.string(), display_name: z.string() }),
    login: z.string(),
    app_role: RoleSchema.nullable(),
    last_seen_at: z.string().nullable(),
    departments: z.array(z.object({ department: DepartmentSchema, signs_off: z.boolean() })),
  }),
);
export type BusinessUser = z.infer<typeof BusinessUserSchema>;

/** One department chosen for a business user, and whether they sign off for it. */
export type Pick = Schemas["Pick"];

/** The org, or null until an admin creates it (the API answers 404). */
export async function fetchOrg(): Promise<Org | null> {
  try {
    return await api("/api/org", OrgSchema);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

export const fetchPeople = () => api("/api/people", z.array(PersonSchema));
export const fetchProjects = () => api("/api/projects", z.array(ProjectSchema));
export const fetchDepartments = () => api("/api/departments", z.array(DepartmentSchema));

/** Creates the org on its first call. */
export const saveOrg = (body: Schemas["OrgIn"]) =>
  api("/api/org", OrgSchema, { method: "PUT", body });

export const uploadLogo = (file: File) => apiSend("/api/org/logo", { method: "PUT", body: file });

/** Admin: sets (or, with null, deletes) the person's accounts in other systems. The API merges
 * per key, so send only the keys that change. */
export const patchIdentities = (id: string, identities: Record<string, string | null>) => {
  const body: Schemas["PersonPatch"] = { identities };
  return api(`/api/people/${encodeURIComponent(id)}`, PersonSchema, { method: "PATCH", body });
};

/** The server makes the slug from the name (ADR 0014 §1); 409 for a name the org already has. */
export const createProject = (body: Schemas["ProjectIn"]) =>
  api("/api/projects", ProjectSchema, { method: "POST", body });

/** Admin: renames a project; the slug never changes. 409 for a name the org has (any case). */
export const renameProject = ({ id, name }: { id: string; name: string }) => {
  const body: Schemas["ProjectPatch"] = { name };
  return api(`/api/projects/${encodeURIComponent(id)}`, ProjectSchema, { method: "PATCH", body });
};

const TakenSchema = z.object({ department_id: z.string() });

/** 409 for a name the org has in any case: the error's `taken` is that department's ID. */
export async function createDepartment(name: string): Promise<Department> {
  try {
    return await api("/api/departments", DepartmentSchema, { method: "POST", body: { name } });
  } catch (error) {
    const taken =
      error instanceof ApiError && error.status === 409 && TakenSchema.safeParse(error.body);
    if (taken && taken.success) throw new DepartmentTaken(taken.data.department_id, error);
    throw error;
  }
}

export class DepartmentTaken extends Error {
  constructor(
    readonly id: string,
    cause: unknown,
  ) {
    super("That department already exists.", { cause });
    this.name = "DepartmentTaken";
  }
}

const usersPath = (projectId: string) =>
  `/api/projects/${encodeURIComponent(projectId)}/business-users`;
const userPath = (projectId: string, id: string) =>
  `${usersPath(projectId)}/${encodeURIComponent(id)}`;

export const fetchBusinessUsers = (projectId: string) =>
  api(usersPath(projectId), z.array(BusinessUserSchema));

export const addBusinessUser = (projectId: string, body: Schemas["BusinessUserIn"]) =>
  api(usersPath(projectId), BusinessUserSchema, { method: "POST", body });

export const patchBusinessUser = (
  projectId: string,
  { id, departments }: { id: string; departments: Pick[] },
) => api(userPath(projectId, id), BusinessUserSchema, { method: "PATCH", body: { departments } });

export const removeBusinessUser = (projectId: string, id: string) =>
  apiSend(userPath(projectId, id), { method: "DELETE" });
