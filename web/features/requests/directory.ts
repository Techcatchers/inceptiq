"use client";

// Who is in a project, by department (ADR 0014): what the pickers list and what the question card
// says about who signs off. From the org's departments and the project's business users; a department
// nobody in the project holds isn't offered (ADR 0014's question 3).
import type { BusinessUser, Department } from "@/features/profile/api";
import { useBusinessUsers, useCurrentProject, useDepartments } from "@/features/profile/hooks";
import { combine } from "@/lib/query";
import { useCr } from "./hooks";

interface Ref {
  id: string;
  display_name: string;
}

export interface DeptEntry {
  id: string;
  name: string;
  /** Its sign-off people in this project. */
  signers: Ref[];
  /** Everyone in it in this project, signers first. */
  members: Ref[];
}

export interface PersonEntry {
  id: string;
  display_name: string;
  login: string;
  departments: { name: string; signs_off: boolean }[];
  last_seen_at: string | null;
}

export interface Directory {
  /** The project's name, for "People in Comp plan FY27". */
  project: string;
  departments: DeptEntry[];
  people: PersonEntry[];
}

const ref = (u: BusinessUser): Ref => ({
  id: u.person.id,
  display_name: u.person.display_name || u.login,
});

/** Departments with someone in the project, in the org's order; people by name. */
export function directory(
  users: BusinessUser[],
  { departments, project }: { departments: Department[]; project: string },
): Directory {
  const holding = (d: Department, signs?: boolean) =>
    users.filter((u) =>
      u.departments.some(
        (m) => m.department.id === d.id && (signs === undefined || m.signs_off === signs),
      ),
    );
  const held = departments
    .map((d) => {
      const signers = holding(d, true).map(ref);
      return {
        id: d.id,
        name: d.name,
        signers,
        members: [...signers, ...holding(d, false).map(ref)],
      };
    })
    .filter((d) => d.members.length > 0);
  const people = users
    .map((u) => ({
      ...ref(u),
      login: u.login,
      departments: u.departments.map((m) => ({ name: m.department.name, signs_off: m.signs_off })),
      last_seen_at: u.last_seen_at,
    }))
    .sort((a, b) => a.display_name.localeCompare(b.display_name, "en"));
  return { project, departments: held, people };
}

/** "Priya Shah and Tomás Ferreira sign off", or that nobody does, so it comes back to you. */
export function signsOffLine(d: DeptEntry): string {
  const names = d.signers.map((p) => p.display_name);
  if (names.length === 0) return "Nobody signs off: it comes back to you";
  const who =
    names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1) ?? ""}` : names[0];
  return `${who ?? ""} ${names.length > 1 ? "sign" : "signs"} off`;
}

/** A person's departments, as a picker row's meta: "Finance · signs off, Compensation". */
export const departmentsLine = (p: PersonEntry) =>
  p.departments.map((d) => (d.signs_off ? `${d.name} · signs off` : d.name)).join(", ");

/** The project's directory: the CR's project when `crId` is given, else the current one. */
export function useDirectory(crId?: string): { data: Directory | null; failed: boolean } {
  const cr = useCr(crId ?? "");
  const { project: current, projects } = useCurrentProject();
  const projectId = crId ? (cr.data?.project_id ?? null) : (current?.id ?? null);
  const project = projects.find((p) => p.id === projectId)?.name ?? "this project";
  const users = useBusinessUsers(projectId);
  const departments = useDepartments();
  const { failure } = combine([users, departments]);
  const data =
    users.data && departments.data
      ? directory(users.data, { departments: departments.data, project })
      : null;
  return { data, failed: Boolean(failure) };
}

/** A question's department in the directory, if anyone in the project holds it. */
export const departmentOf = (
  directory: Directory | null,
  q: { department: { id: string } | null },
) => directory?.departments.find((d) => d.id === q.department?.id) ?? null;

/** Who signs off for a question's department, leaving out `without` (the requester, the viewer). */
export const signersOf = (
  directory: Directory | null,
  q: { department: { id: string } | null },
  without: (string | null | undefined)[] = [],
): Ref[] => departmentOf(directory, q)?.signers.filter((p) => !without.includes(p.id)) ?? [];
