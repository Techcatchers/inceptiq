// The change-request API (ADR 0004 §7): Home's composer and Recent, the CR page's tabs, questions
// and the inbox, Simulate's engine runs, and Impact (ADR 0007). Every call goes through the typed
// client; the backend is the real gate (only the routed person answers, only the owner approves).
import { z } from "zod";
import { api, apiSend, type Schemas } from "@/lib/api/client";
import { CallDetail } from "./call-detail";
import { TimelineSteps } from "./steps";
import { Behaviour, Example, Expense, Simulation, type Rules } from "./engine-schemas";
import { Impact } from "./impact-schemas";
import { CrList } from "./list-schemas";
import { TicketsSchema } from "./ticket-schemas";
import {
  Accepted,
  Cr,
  Entry,
  ForYou,
  InboxItem,
  PersonOnCr,
  Question,
  Risk,
  TimelineEvent,
} from "./schemas";

const enc = encodeURIComponent;
const project = (pid: string) => `/api/projects/${enc(pid)}`;
const cr = (id: string) => `/api/crs/${enc(id)}`;

/** 202: queued. The same key in a project gives the same CR, so a retry never makes two. `body` is
 * create_cr's: the text, plus `from_suggestion` when it started from a Home suggestion. */
export const createCr = (pid: string, body: Schemas["CrIn"], key: string) =>
  api(`${project(pid)}/crs`, Accepted, {
    method: "POST",
    body,
    headers: { "Idempotency-Key": key },
  });

/** One page of one of Requests' lists: `query` is `listQuery`'s (`scope` is `mine`, `involved`,
 * `completed` or `archived`), `offset` the rows already shown. */
export const fetchCrList = (pid: string, query: Record<string, string>, offset = 0) =>
  api(
    `${project(pid)}/crs?${new URLSearchParams({ ...query, offset: String(offset) }).toString()}`,
    CrList,
  );

/** Home's Recent: every request the caller can see (`scope=all`), newest update first.
 * Note: the API's cap of 100 rows, so Recent's "N requests" counts at most 100; page with
 * `fetchCrList` if a project's Recent ever holds more. */
export const fetchCrs = (pid: string) =>
  api(`${project(pid)}/crs?scope=all&limit=100`, CrList).then((list) => list.rows);
export const fetchCr = (id: string) => api(cr(id), Cr);
export const fetchForYou = (id: string) => api(`${cr(id)}/for-you`, ForYou);
export const fetchConversation = (id: string) => api(`${cr(id)}/conversation`, z.array(Entry));
export const fetchPeople = (id: string) => api(`${cr(id)}/people`, z.array(PersonOnCr));
export const fetchRisk = (id: string) => api(`${cr(id)}/risk`, Risk);
export const fetchTimeline = (id: string) => api(`${cr(id)}/timeline`, z.array(TimelineEvent));
/** null for anyone but an admin. */
export const fetchTimelineSteps = (id: string) => api(`${cr(id)}/timeline/steps`, TimelineSteps);
export const fetchCallDetail = (id: string, run: string) =>
  api(`${cr(id)}/timeline/calls/${encodeURIComponent(run)}`, CallDetail);
/** Poll every 2 s while `state` is `exploring` (ADR 0007 §6). */
export const fetchImpact = (id: string) => api(`${cr(id)}/impact`, Impact);
export const fetchBehaviour = (id: string) => api(`${cr(id)}/behaviour`, Behaviour);
/** 404 until the behaviour can be shown, or when no reading is marked Forecast. */
export const fetchExpense = (id: string) => api(`${cr(id)}/expense`, Expense);
/** Every project's open questions, or one project's (the bell's). */
export const fetchInbox = (pid?: string) =>
  api(`/api/inbox${pid ? `?project_id=${enc(pid)}` : ""}`, z.array(InboxItem));
export const fetchExamples = (pid: string) => api(`${project(pid)}/examples`, z.array(Example));

/** The project's tickets no CR was made from, for the composer's Attach: the newest change first, at
 * most `limit` of them, with `state` saying what Attach should be. 403 for a viewer. */
export const fetchTickets = (pid: string) => api(`${project(pid)}/tickets`, TicketsSchema);

/** A reply. `mentions` (the owner's only: 403 for anyone else) are departments, each as all of its
 * roles, at most 3 (ADR 0010 §2); the text is never scanned for "@". */
export const postMessage = (id: string, body: Schemas["ReplyIn"]) =>
  api(`${cr(id)}/messages`, Entry, { method: "POST", body });

/** The owner, once a missing role is held: route again the questions nobody was asked. */
export const rerouteCr = (id: string) => api(`${cr(id)}/reroute`, Cr, { method: "POST" });

export const retryCr = (id: string) => api(`${cr(id)}/retry`, Accepted, { method: "POST" });

/** The requester only (403 for anyone else, an admin included); 409 once it's approved for
 * development, or already archived (or not, to unarchive). Both answer the CR. */
export const archiveCr = (id: string) => api(`${cr(id)}/archive`, Cr, { method: "POST" });
export const unarchiveCr = (id: string) => api(`${cr(id)}/unarchive`, Cr, { method: "POST" });
/** Stop LOGIQ (ADR 0008 §6): the CR on hold, once the job has really stopped (the backend waits up
 * to 5 s); 403 unless the owner or an admin; 409 when nothing is running. */
export const cancelCr = (id: string) => api(`${cr(id)}/cancel`, Cr, { method: "POST" });

/** Edit the request and run LOGIQ again, or run it again as written (the same text): 202; 409 once
 * the text is read-only or nothing was cancelled or failed. */
export const editCr = (id: string, text: string) =>
  api(cr(id), Accepted, { method: "PATCH", body: { text } });

/** Pinned to the fingerprint the owner saw: 403 for anyone else, 409 once it has moved on. */
export const approveBehaviour = (id: string, fingerprint: string) =>
  api(`${cr(id)}/behaviour/approval`, Behaviour, { method: "POST", body: { fingerprint } });

/** On a CR with no seeded examples, also pinned to the simulation the owner saw (ADR 0012 §8.7):
 * 409 when another is current, while PROTOLAB runs, or with the contract's problems (an open guess
 * among them); then PACTIQ builds the contract. The CR, read again, carries the outcome. */
export const approveSimulation = (id: string, body: Schemas["ApprovalIn"]) =>
  apiSend(`${cr(id)}/behaviour/approval`, { method: "POST", body });

export type AnswerBody = { option_id: string } | { other_text: string };

/** 403 unless the question is routed to the caller or on their own CR; 409 once it's closed. The
 * requester's answer on a role they don't hold comes back `stated`. */
export const answerQuestion = (qid: string, body: AnswerBody) =>
  api(`/api/questions/${enc(qid)}/answers`, Question, { method: "POST", body });

/** The requirement owner settles a dispute with one of the answers; 409 unless it's disputed. */
export const resolveQuestion = (qid: string, body: AnswerBody) =>
  api(`/api/questions/${enc(qid)}/resolution`, Question, { method: "POST", body });

/** The requester asks a department (its sign-off people) or one person (ADR 0010 §2, ADR 0014 §5):
 * 403 unless the CR's owner, 409 once it isn't waiting on them. */
export const askDepartment = (qid: string, body: Schemas["AskIn"]) =>
  api(`/api/questions/${enc(qid)}/department`, Question, { method: "POST", body });

/** A sign-off person hands their department's question to someone in it (ADR 0014 §3). */
export const assignQuestion = (qid: string, body: Schemas["AssignIn"]) =>
  api(`/api/questions/${enc(qid)}/assign`, Question, { method: "POST", body });

export const remindQuestion = (qid: string) =>
  apiSend(`/api/questions/${enc(qid)}/reminders`, { method: "POST" });

export const suggestReroute = (qid: string, text: string) =>
  apiSend(`/api/questions/${enc(qid)}/reroute-suggestions`, { method: "POST", body: { text } });

/** Stateless: recompute examples under changed rules. Nothing is stored. */
export const runSimulation = (pid: string, runs: { example_id: string; rules: Rules }[]) =>
  api(`${project(pid)}/simulations`, Simulation, { method: "POST", body: { runs } });
