"use client";

// Queries for the profile, shared by the app frame and Integrations, plus the tab's current project.
import { useCallback, useEffect, useSyncExternalStore } from "react";
import { useIdentity } from "@/lib/auth/identity";
import { AUTH_UNAUTHORIZED_EVENT } from "@/lib/auth/session";
import { useMutation, useQuery, useQueryClient } from "@/lib/query";
import {
  addBusinessUser,
  createDepartment,
  createProject,
  fetchBusinessUsers,
  fetchDepartments,
  fetchOrg,
  fetchPeople,
  fetchProjects,
  patchBusinessUser,
  removeBusinessUser,
  renameProject,
  saveOrg,
  uploadLogo,
  type Pick,
  type Project,
} from "./api";
import { choiceLogin, parseChoice, resolveChoice, type ProjectChoice } from "./helpers";

const ORG_KEY = ["org"] as const;
export const PEOPLE_KEY = ["people"] as const;
const PROJECTS_KEY = ["projects"] as const;
const DEPARTMENTS_KEY = ["departments"] as const;
const usersKey = (projectId: string) => ["business-users", projectId] as const;

export const useOrg = () => useQuery({ queryKey: ORG_KEY, queryFn: fetchOrg });
export const usePeople = () => useQuery({ queryKey: PEOPLE_KEY, queryFn: fetchPeople });
export const useProjects = () => useQuery({ queryKey: PROJECTS_KEY, queryFn: fetchProjects });
export const useDepartments = () =>
  useQuery({ queryKey: DEPARTMENTS_KEY, queryFn: fetchDepartments });

/** A project's business users; idle without a project. */
export const useBusinessUsers = (projectId: string | null) =>
  useQuery({
    queryKey: usersKey(projectId ?? ""),
    queryFn: () => fetchBusinessUsers(projectId ?? ""),
    enabled: projectId !== null,
  });

// The tab's project. Each tab keeps the project it loaded
// with, in sessionStorage, which survives the full-page trip to a vendor and back (ADR 0002 §4) and is
// never synced from other tabs. The last choice, per login, is in localStorage: a new tab, or the
// first load after sign-in, starts from it, and logout() keeps it. Both carry the login: a tab's
// choice made as someone else is ignored, and a 401 (signed out, or the session ended) clears it.
const TAB_KEY = "iq_project";
/** The last choice's key for a login (logout() keeps every key with this prefix). */
const lastChoiceKey = (login: string) => `${TAB_KEY}:${login}`;

const NO_PROJECTS: Project[] = [];
const listeners = new Set<() => void>();
const notify = () => {
  for (const listener of listeners) listener();
};
const signedOut = () => {
  window.sessionStorage.removeItem(TAB_KEY);
  notify();
};
const subscribe = (listener: () => void) => {
  if (listeners.size === 0) window.addEventListener(AUTH_UNAUTHORIZED_EVENT, signedOut);
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0) window.removeEventListener(AUTH_UNAUTHORIZED_EVENT, signedOut);
  };
};

/** The tab's stored choice, as stored (a string, so a snapshot compares by value). An empty tab
 * starts from the login's last choice, copied in once (idempotent, so safe while rendering). */
function readTab(login: string): string | null {
  const tab = window.sessionStorage.getItem(TAB_KEY);
  if (tab !== null && choiceLogin(tab) === login) return tab;
  const last = window.localStorage.getItem(lastChoiceKey(login));
  if (last !== null) window.sessionStorage.setItem(TAB_KEY, last);
  else if (tab !== null) window.sessionStorage.removeItem(TAB_KEY); // someone else's
  return last;
}

function writeChoice(login: string, choice: ProjectChoice) {
  const raw = JSON.stringify({ login, ...choice });
  window.sessionStorage.setItem(TAB_KEY, raw);
  if ("gone" in choice) window.localStorage.removeItem(lastChoiceKey(login));
  else window.localStorage.setItem(lastChoiceKey(login), raw);
  notify();
}

export function useCurrentProject(): {
  project: Project | null;
  projects: Project[];
  /** Projects are still loading: `project` is null for now, not because there are none. */
  pending: boolean;
  /** Projects didn't load (and none are cached); the stored choice is kept. */
  error: Error | null;
  /** Nothing is chosen in this tab and there's more than one project: Home asks. */
  needsChoice: boolean;
  /** The name of the stored choice when it's no longer listed. */
  gone: string | null;
  select: (project: { slug: string; name: string }) => void;
} {
  const login = useIdentity()?.user ?? "";
  const query = useProjects();
  const projects = query.data ?? NO_PROJECTS;
  const raw = useSyncExternalStore(
    subscribe,
    () => readTab(login),
    () => null,
  );
  const { project, gone, write } = resolveChoice(projects, parseChoice(raw));
  const loaded = query.data !== undefined;
  // The only project is stored, and a stale choice is cleared, once projects have loaded.
  const pendingWrite = loaded && write ? JSON.stringify(write) : null;
  useEffect(() => {
    const next = parseChoice(pendingWrite);
    if (next) writeChoice(login, next);
  }, [pendingWrite, login]);
  const select = useCallback(
    ({ slug, name }: { slug: string; name: string }) => {
      writeChoice(login, { slug, name });
    },
    [login],
  );
  return {
    project,
    projects,
    pending: query.isPending,
    error: loaded ? null : query.error,
    needsChoice: loaded && !project && projects.length > 1,
    gone,
    select,
  };
}

// After New project: the new project's people card focuses Add a person once it's ready, and says
// what happened in its own status region (Home, where the dialog was, has gone by then).
let addFocus: string | null = null;
export const requestAddFocus = (said: string) => {
  addFocus = said;
};
/** What to announce, once after requestAddFocus(); null otherwise. */
export function takeAddFocus(): string | null {
  const was = addFocus;
  addFocus = null;
  return was;
}

// The logo's cache-buster: bumped only by a successful upload, so a refetch doesn't reload the image.
const LOGO_VERSION_KEY = ["logo-version"] as const;

/** The logo's URL, or null when there's none. */
export function useLogoUrl(hasLogo: boolean): string | null {
  const { data: version } = useQuery({
    queryKey: LOGO_VERSION_KEY,
    queryFn: () => 0,
    initialData: 0,
    staleTime: Infinity,
  });
  return hasLogo ? `/api/org/logo?v=${String(version)}` : null;
}

/** The org card's Save: the org (created on the first call), then the logo if one was chosen. */
export function useSaveOrg() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ slug, name, logo }: { slug: string; name: string; logo: File | null }) => {
      await saveOrg({ slug, name });
      if (logo) {
        await uploadLogo(logo);
        client.setQueryData(LOGO_VERSION_KEY, Date.now());
      }
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ORG_KEY }),
  });
}

export function useCreateProject() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => createProject({ name }),
    // Listed at once, so the dialog needn't wait for the refetch, and the tab's choice of it never
    // reads as gone (nor is the only other project written back) while the list refetches.
    onSuccess: (made) => {
      client.setQueryData<Project[]>(PROJECTS_KEY, (old) => [...(old ?? []), made]);
      void client.invalidateQueries({ queryKey: PROJECTS_KEY });
    },
  });
}

/** A renamed project keeps its slug: the tab's choice and the login's last choice of it take the
 * new name, so Home's headline and its "gone" message use it. */
function renameChoice(login: string, { slug, name }: Project) {
  const stores = [
    [window.sessionStorage, TAB_KEY],
    [window.localStorage, lastChoiceKey(login)],
  ] as const;
  for (const [store, key] of stores) {
    const raw = store.getItem(key);
    const choice = parseChoice(raw);
    if (raw && choiceLogin(raw) === login && choice && "slug" in choice && choice.slug === slug)
      store.setItem(key, JSON.stringify({ login, slug, name }));
  }
  notify();
}

export function useRenameProject() {
  const client = useQueryClient();
  const login = useIdentity()?.user ?? "";
  return useMutation({
    mutationFn: renameProject,
    onSuccess: (renamed) => {
      client.setQueryData<Project[]>(PROJECTS_KEY, (old) =>
        old?.map((p) => (p.id === renamed.id ? renamed : p)),
      );
      renameChoice(login, renamed);
      void client.invalidateQueries({ queryKey: PROJECTS_KEY });
    },
  });
}

export function useCreateDepartment() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: createDepartment,
    onSuccess: () => client.invalidateQueries({ queryKey: DEPARTMENTS_KEY }),
  });
}

/** Add, change and remove a project's business users; each refreshes the list (and the org's
 * people, since adding someone new creates them). */
export function useBusinessUserWrites(projectId: string) {
  const client = useQueryClient();
  const onSuccess = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: usersKey(projectId) }),
      client.invalidateQueries({ queryKey: PEOPLE_KEY }),
    ]);
  const add = useMutation({
    mutationFn: (body: { login: string; departments: Pick[] }) => addBusinessUser(projectId, body),
    onSuccess,
  });
  const patch = useMutation({
    mutationFn: (body: { id: string; departments: Pick[] }) => patchBusinessUser(projectId, body),
    onSuccess,
  });
  const remove = useMutation({
    mutationFn: (id: string) => removeBusinessUser(projectId, id),
    onSuccess,
  });
  return { add, patch, remove };
}

/** Ask before the tab closes or reloads while there are unsaved edits. Note: the browser's
 * beforeunload only; in-app links leave without asking. */
export function useUnsavedWarning(dirty: boolean): void {
  useEffect(() => {
    if (!dirty) return undefined;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
    };
  }, [dirty]);
}
