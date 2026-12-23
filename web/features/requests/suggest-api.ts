// Home's starter suggestions (ADR 0009 §6) through the typed client. The GET only reads rows, never
// generates. Refresh is 202, or 409 while a run is queued or running; dismiss and its undo (DELETE)
// are safe to repeat. Refresh, dismiss and undo are 403 for viewers.
import { api, apiSend } from "@/lib/api/client";
import { Suggestions } from "./suggest-schemas";

const enc = encodeURIComponent;
const project = (pid: string) => `/api/projects/${enc(pid)}`;

export const fetchSuggestions = (pid: string) => api(`${project(pid)}/suggestions`, Suggestions);
export const refreshSuggestions = (pid: string) =>
  apiSend(`${project(pid)}/suggestions/refresh`, { method: "POST" });
const dismissPath = (pid: string, sid: string) => `${project(pid)}/suggestions/${enc(sid)}/dismiss`;
export const dismissSuggestion = (pid: string, sid: string) =>
  apiSend(dismissPath(pid, sid), { method: "POST" });
export const undismissSuggestion = (pid: string, sid: string) =>
  apiSend(dismissPath(pid, sid), { method: "DELETE" });
