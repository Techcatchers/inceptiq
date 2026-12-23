// The CR worlds' departments (ADR 0014 §6), by name, from the org's list (test/fixtures.ts), so a
// question's department, the project's business users and the pickers all share IDs.
import { DEPARTMENTS, type S } from "./fixtures";

/** An org department by name. */
export function dept(name: string): S["DepartmentRef"] {
  const found = DEPARTMENTS.find((d) => d.name === name);
  if (!found) throw new Error(name);
  return found;
}

/** Every department, so a fixture can read one back from the ID a request sent. */
export const DEPARTMENT_REFS: S["DepartmentRef"][] = DEPARTMENTS;
