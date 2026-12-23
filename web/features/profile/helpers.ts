// Pure logic for the business profile (ADR 0014): the org's slug and logo checks, and the people
// card's words about business users, departments and who signs off. No React here, so it's tested on
// its own.
import { formatClock, formatDayMonth } from "@/lib/dates";
import type { BusinessUser, Department, Person, Pick, Project } from "./api";

export function slugify(name: string): string {
  return name
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "") // strip accents: "Tomás" -> "Tomas"
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 40);
}

/** ADR 0002 §2: PNG, JPEG or WebP, at most 256 KB. No SVG, which can carry script. */
export const LOGO_TYPES = ["image/png", "image/jpeg", "image/webp"];

export function logoProblem(file: File): string | null {
  if (!LOGO_TYPES.includes(file.type)) return "Use a PNG, JPEG or WebP image.";
  if (file.size > 256 * 1024) return "Use an image of 256 KB or less.";
  return null;
}

export const userName = (user: BusinessUser) => user.person.display_name || user.login;

/** "Sofia Lindqvist (sofia@kestrel.example)", the login only where it adds something: who created
 * the project, so people know whom to ask about it. Null where it wasn't recorded. */
export function ownerName(project: Project): string | null {
  const owner = project.owner;
  if (!owner) return null;
  const name = owner.display_name || owner.login;
  return name === owner.login ? name : `${name} (${owner.login})`;
}

/** The people card's "Owner: …", or "Owner not recorded". */
export const ownerLine = (project: Project) => {
  const name = ownerName(project);
  return name ? `Owner: ${name}` : "Owner not recorded";
};

/** Added by email and not signed in yet: the email stands in for the name. */
export const invitedByEmail = (user: BusinessUser) =>
  user.app_role === null && user.login.includes("@") && userName(user) === user.login;

/** "Priya Shah", "Priya Shah and Tomás Ferreira", "A, B and C". */
export function joinNames(names: string[]): string {
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names.at(-1) ?? ""}`;
}

const people = (n: number, other: boolean) =>
  `${String(n)} ${other ? "other " : ""}${n === 1 ? "person" : "people"}`;

/** You first, then by name. */
export function sortUsers(users: BusinessUser[], me: string | null): BusinessUser[] {
  const mine = (u: BusinessUser) =>
    me !== null && u.login.toLowerCase() === me.toLowerCase() ? 0 : 1;
  return [...users].sort(
    (a, b) => mine(a) - mine(b) || userName(a).localeCompare(userName(b), "en"),
  );
}

/** A user's departments, those they sign off for first. */
export const memberships = (user: BusinessUser) =>
  [...user.departments].sort((a, b) => Number(b.signs_off) - Number(a.signs_off));

/** "Signed in today, 09:12" or "Signed in 16 Nov". */
export function signedIn(iso: string, now: Date = new Date()): string {
  const today = new Date(iso).toDateString() === now.toDateString();
  return `Signed in ${today ? `today, ${formatClock(iso)}` : formatDayMonth(iso)}`;
}

/** Departments someone in the project holds, with nobody signing off: each with its first member
 * (in the table's order), for the notice's Edit button. */
export function noSignOff(
  sorted: BusinessUser[],
): { department: Department; first: BusinessUser }[] {
  const found = new Map<string, { department: Department; first: BusinessUser; signs: boolean }>();
  for (const user of sorted) {
    for (const m of user.departments) {
      const seen = found.get(m.department.id);
      if (seen) seen.signs ||= m.signs_off;
      else
        found.set(m.department.id, { department: m.department, first: user, signs: m.signs_off });
    }
  }
  return [...found.values()]
    .filter((d) => !d.signs)
    .map(({ department, first }) => ({ department, first }))
    .sort((a, b) => a.department.name.localeCompare(b.department.name, "en"));
}

const membersOf = (deptId: string, users: BusinessUser[], without: string | null) =>
  users.filter((u) => u.id !== without && u.departments.some((m) => m.department.id === deptId));

const signersOf = (deptId: string, users: BusinessUser[], without: string | null) =>
  users.filter(
    (u) => u.id !== without && u.departments.some((m) => m.department.id === deptId && m.signs_off),
  );

/** The meta under a department in the person dialog: who is in it in this project, counting others
 * only when editing. `warn` when its members have nobody who signs off. */
export function departmentMeta(
  deptId: string,
  users: BusinessUser[],
  { editing, project }: { editing: string | null; project: string },
): { text: string; warn: boolean } {
  const other = editing !== null;
  const members = membersOf(deptId, users, editing);
  if (members.length === 0) {
    return { text: other ? `Nobody else in ${project}` : `Nobody in ${project} yet`, warn: false };
  }
  const signers = signersOf(deptId, users, editing).map(userName);
  const count = people(members.length, other);
  if (signers.length === 0) {
    return { text: `Nobody ${other ? "else " : ""}signs off · ${count}`, warn: true };
  }
  return {
    text: `${joinNames(signers)} ${signers.length === 1 ? "signs" : "sign"} off · ${count}`,
    warn: false,
  };
}

/** Editing turns off the department's last sign-off: they signed off for it, the picks no longer
 * do, and nobody else in the project does. A warning, never a block. */
export function losesLastSignOff(
  deptId: string,
  { user, users, picks }: { user: BusinessUser | null; users: BusinessUser[]; picks: Pick[] },
): boolean {
  if (!user) return false;
  const did = user.departments.some((m) => m.department.id === deptId && m.signs_off);
  const does = picks.some((p) => p.department_id === deptId && p.signs_off);
  return did && !does && signersOf(deptId, users, user.id).length === 0;
}

/** What removing someone does to the departments they sign off for, one sentence each. */
export function removeConsequences(user: BusinessUser, users: BusinessUser[]): string[] {
  return memberships(user)
    .filter((m) => m.signs_off)
    .map(({ department: d }) => {
      const others = signersOf(d.id, users, user.id).map(userName);
      if (others.length === 0) {
        return `${d.name} will have nobody who signs off, so its questions go back to the requester.`;
      }
      return `${joinNames(others)} still ${others.length === 1 ? "signs" : "sign"} off for ${d.name}.`;
    });
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const USERNAME = /^[\p{L}\p{N}._-]+$/u;

/** Why a typed username or email can't be sent, or null. */
export function loginProblem(login: string): string | null {
  const value = login.trim();
  if (!value) return "Enter a username or an email address.";
  return EMAIL.test(value) || USERNAME.test(value)
    ? null
    : "That isn't a username or an email address.";
}

/** Someone already in the project with this login, in any case. */
export const findByLogin = (users: BusinessUser[], login: string) =>
  users.find((u) => u.login.toLowerCase() === login.trim().toLowerCase()) ?? null;

/** The first name, for "Remove Priya" and "Edit Priya instead". */
export const firstName = (name: string) => name.split(/[\s@]/)[0] ?? name;

/** The admins to ask, by name: "Sofia Lindqvist", or "Sofia Lindqvist and Joel Mensah". */
export function adminNames(people: Person[]): string | null {
  const names = people.filter((p) => p.app_role === "admin").map((p) => p.display_name ?? p.login);
  if (names.length === 0) return null;
  return names.length === 1
    ? (names[0] ?? null)
    : `${names.slice(0, -1).join(", ")} and ${names.at(-1) ?? ""}`;
}

/** What a tab keeps of its project: the choice, or the
 * name of one that's gone, so Home's ask can say so. */
export type ProjectChoice = { slug: string; name: string } | { gone: string };

/** A stored choice, or null when there's none or it doesn't parse. */
export function parseChoice(raw: string | null): ProjectChoice | null {
  if (!raw) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value !== "object" || value === null) return null;
    const v = value as Record<string, unknown>;
    if (typeof v.slug === "string" && typeof v.name === "string")
      return { slug: v.slug, name: v.name };
    if (typeof v.gone === "string") return { gone: v.gone };
  } catch {
    // Not ours (the old plain slug): as if nothing were chosen.
  }
  return null;
}

/** The login a stored choice was made as, or null. */
export function choiceLogin(raw: string): string | null {
  try {
    const value: unknown = JSON.parse(raw);
    const login = (value as { login?: unknown } | null)?.login;
    return typeof login === "string" ? login : null;
  } catch {
    return null;
  }
}

/** The tab's project from its stored choice: the stored one while it's listed, else the only project,
 * else none. `gone` names a stored choice that's no longer listed; `write` is what to store instead
 * (null: keep what's stored). */
export function resolveChoice(
  projects: Project[],
  stored: ProjectChoice | null,
): { project: Project | null; gone: string | null; write: ProjectChoice | null } {
  const found = stored && "slug" in stored ? projects.find((p) => p.slug === stored.slug) : null;
  if (found) return { project: found, gone: null, write: null };
  const [only] = projects;
  if (only && projects.length === 1) {
    return { project: only, gone: null, write: { slug: only.slug, name: only.name } };
  }
  if (!stored) return { project: null, gone: null, write: null };
  if ("gone" in stored) return { project: null, gone: stored.gone, write: null };
  return { project: null, gone: stored.name, write: { gone: stored.name } };
}

/** The longest project name, trimmed: Home's headline holds it. */
export const MAX_PROJECT_NAME = 60;

/** The listed project of this name (trimmed, any case), or null. `except` is the project being
 * renamed: its own name in another case isn't taken. */
const takenBy = (projects: Project[], typed: string, except?: string) =>
  projects.find((p) => p.id !== except && p.name.trim().toLowerCase() === typed.toLowerCase()) ??
  null;

/** The words the web and the server both use for a name the org has (`core/db/repos/profile.py`
 * `_name_taken`), so a clash only the server saw is recognisable in its 409. */
const NAME_TAKEN = "There's already a project called";

/** The refusal for a name the org has (trimmed, any case), naming the project as it's listed. */
const nameTaken = (projects: Project[], typed: string, except?: string) =>
  `${NAME_TAKEN} ${takenBy(projects, typed, except)?.name ?? typed}. Choose another name.`;

/** Why a trimmed project name is refused (New project and Rename), or null. */
export function projectNameRefusal(
  projects: Project[],
  typed: string,
  except?: string,
): string | null {
  if (!typed) return "Enter a name for the project.";
  if (typed.length > MAX_PROJECT_NAME) return `Use at most ${String(MAX_PROJECT_NAME)} characters.`;
  return takenBy(projects, typed, except) ? nameTaken(projects, typed, except) : null;
}

/** A server detail as a sentence: some are fragments ("create the org first"). */
function asSentence(detail: string): string {
  const text = detail.trim();
  if (!text) return "The request was refused, and the server didn't say why.";
  return `${text.slice(0, 1).toUpperCase()}${text.slice(1)}${/[.!?]$/.test(text) ? "" : "."}`;
}

/** What a 409 from create or rename means, given the server's `detail`. The name is taken when the
 * client can see the clash, and when only the server could (another admin took the name between the
 * list and the submit, which the server's own detail names): both read as `nameTaken` does, in the
 * words the person just typed and with what to do next. Any other 409 is the server's own reason —
 * "create the org first" on an install with no business profile, which the web used to report as a
 * clash with a project that doesn't exist. */
export function projectConflict(
  projects: Project[],
  typed: string,
  { detail, except }: { detail: string; except?: string },
): string {
  const clash = takenBy(projects, typed, except) !== null;
  return clash || detail.trim().startsWith(NAME_TAKEN)
    ? nameTaken(projects, typed, except)
    : asSentence(detail);
}
