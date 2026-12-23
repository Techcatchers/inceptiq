"use client";

// What the person dialog holds and does (ADR 0014): the login
// (on Add), the departments chosen with who signs off, the refusals in each field's words, and the
// add, save and remove calls. Nothing typed is cleared by a refusal or a failure.
import { useState } from "react";
import { ApiError, messageOf } from "@/lib/api/client";
import type { BusinessUser, Department, Pick, Project } from "./api";
import { findByLogin, loginProblem, userName } from "./helpers";
import { useBusinessUserWrites } from "./hooks";

export type Opened = { mode: "add" } | { mode: "edit"; user: BusinessUser };

export interface Outcome {
  /** Announced once, politely. */
  said: string;
  /** The row is gone: focus goes to Add a person. */
  removed?: boolean;
}

export interface LoginError {
  text: string;
  /** "Edit Priya instead": someone already in the project. */
  editInstead?: BusinessUser;
}

interface Args {
  opened: Opened;
  project: Project;
  users: BusinessUser[];
  onClose: (outcome?: Outcome) => void;
}

const picksOf = (opened: Opened): Pick[] =>
  opened.mode === "edit"
    ? opened.user.departments.map((m) => ({
        department_id: m.department.id,
        signs_off: m.signs_off,
      }))
    : [];

/** "Priya Shah is already in Comp plan FY27.", with Edit instead; null for someone new. */
function alreadyIn(users: BusinessUser[], typed: string, project: string): LoginError | null {
  const dup = findByLogin(users, typed);
  return dup ? { text: `${userName(dup)} is already in ${project}.`, editInstead: dup } : null;
}

/** The departments chosen, with who signs off, and those created in this dialog. */
function usePicks(opened: Opened, onChange: () => void) {
  const [picks, setPicks] = useState<Pick[]>(() => picksOf(opened));
  const [created, setCreated] = useState<Department[]>([]);
  const toggle = (id: string, on: boolean) => {
    onChange();
    setPicks((now) =>
      on
        ? [...now, { department_id: id, signs_off: false }]
        : now.filter((p) => p.department_id !== id),
    );
  };
  const setSignsOff = (id: string, on: boolean) => {
    setPicks((now) => now.map((p) => (p.department_id === id ? { ...p, signs_off: on } : p)));
  };
  /** A department chosen from Create department: listed and tagged New when `isNew`. */
  const choose = (department: Department, isNew: boolean) => {
    if (isNew) setCreated((now) => [...now, department]);
    if (!picks.some((p) => p.department_id === department.id)) toggle(department.id, true);
  };
  return { picks, created, toggle, setSignsOff, choose };
}

interface Errors {
  login: LoginError | null;
  departments: string | null;
  /** Any other failure, for the dialog's danger banner. */
  failure: string | null;
}

const NONE: Errors = { login: null, departments: null, failure: null };
const NO_DEPARTMENT = "Choose at least one department.";

/** The refusals before anything is sent. */
function check(typed: string, { editing, picks, users, project }: Omit<Context, "login">): Errors {
  const problem = editing ? null : loginProblem(typed);
  const login = editing ? null : problem ? { text: problem } : alreadyIn(users, typed, project);
  return { login, departments: picks.length === 0 ? NO_DEPARTMENT : null, failure: null };
}

interface Context {
  editing: BusinessUser | null;
  login: string;
  picks: Pick[];
  users: BusinessUser[];
  project: string;
}

/** The API's refusal, in the field it belongs to. */
function refusal(error: unknown, { editing, login, picks, users, project }: Context): Errors {
  const status = error instanceof ApiError ? error.status : 0;
  if (status === 409 && !editing) {
    const found = alreadyIn(users, login, project) ?? { text: `They're already in ${project}.` };
    return { ...NONE, login: found };
  }
  if (status === 422 && picks.length === 0) return { ...NONE, departments: NO_DEPARTMENT };
  return { ...NONE, failure: messageOf(error) };
}

export function usePersonForm({ opened, project, users, onClose }: Args) {
  const editing = opened.mode === "edit" ? opened.user : null;
  const writes = useBusinessUserWrites(project.id);
  const [login, setLogin] = useState("");
  const [errors, setErrors] = useState<Errors>(NONE);
  const [confirming, setConfirming] = useState(false);
  const chosen = usePicks(opened, () => {
    setErrors((now) => ({ ...now, departments: null }));
  });
  const context: Context = { editing, login, picks: chosen.picks, users, project: project.name };
  const done = (outcome: Outcome) => () => {
    onClose(outcome);
  };
  const onError = (error: unknown) => {
    setErrors(refusal(error, context));
  };

  /** False when a field refused it, so the dialog can focus that field. */
  const submit = (): boolean => {
    const typed = login.trim();
    const found = check(typed, context);
    setErrors(found);
    if (found.login || found.departments) return false;
    const departments = chosen.picks;
    if (editing) {
      const onSuccess = done({ said: `Saved ${userName(editing)}.` });
      writes.patch.mutate({ id: editing.id, departments }, { onSuccess, onError });
    } else {
      const onSuccess = done({ said: `Added ${typed} to ${project.name}.` });
      writes.add.mutate({ login: typed, departments }, { onSuccess, onError });
    }
    return true;
  };

  const remove = () => {
    if (!editing) return;
    const said = `Removed ${userName(editing)} from ${project.name}.`;
    writes.remove.mutate(editing.id, {
      onSuccess: done({ said, removed: true }),
      onError: (error) => {
        setConfirming(false);
        setErrors({ ...NONE, failure: messageOf(error) });
      },
    });
  };

  return {
    ...chosen,
    editing,
    login,
    setLogin: (value: string) => {
      setLogin(value);
      setErrors((now) => ({ ...now, login: null }));
    },
    loginError: errors.login,
    departmentsError: errors.departments,
    failure: errors.failure,
    pending: writes.add.isPending || writes.patch.isPending || writes.remove.isPending,
    removing: writes.remove.isPending,
    confirming,
    setConfirming,
    submit,
    remove,
  };
}

/** What the person dialog holds and does. */
export type PersonForm = ReturnType<typeof usePersonForm>;
