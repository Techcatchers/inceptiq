"use client";

// Queries and actions for change requests (ADR 0004 §7). Updates are polled, not streamed (§10 row
// 2): the CR is re-read every 2 s while LOGIQ runs, and when its status or card version moves, every
// tab's data is read again. The tabs' queries start together, never in a chain.
import { useEffect, useRef, useState } from "react";
import { messageOf, type Schemas } from "@/lib/api/client";
import { contractKey } from "@/features/contract/hooks";
import { usePeople } from "@/features/profile/hooks";
import { useIdentity } from "@/lib/auth/identity";
import {
  keepPreviousData,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from "@/lib/query";
import {
  answerQuestion,
  askDepartment,
  assignQuestion,
  approveBehaviour,
  approveSimulation,
  archiveCr,
  cancelCr,
  createCr,
  editCr,
  fetchBehaviour,
  fetchConversation,
  fetchCr,
  fetchCrs,
  fetchExamples,
  fetchExpense,
  fetchForYou,
  fetchImpact,
  fetchInbox,
  fetchPeople,
  fetchRisk,
  fetchTimeline,
  fetchCallDetail,
  fetchTimelineSteps,
  postMessage,
  remindQuestion,
  resolveQuestion,
  rerouteCr,
  retryCr,
  runSimulation,
  suggestReroute,
  unarchiveCr,
  type AnswerBody,
} from "./api";
import type { Rules } from "./engine-schemas";
import { statusOf } from "./helpers";
import { retryNote, retryState, signatureOf, type RetryWait } from "./impact";
import { suggestionsKey } from "./useSuggestions";
import { ticketsKey } from "./useTickets";

const POLL_MS = 2_000;
/** A list with a running row is read again this often; with none, only on focus (the design). */
export const LIST_POLL_MS = 15_000;
const crKey = (id: string) => ["cr", id] as const;
const INBOX = ["inbox"] as const;

// Home's Recent: under ["crs", pid], so invalidating it refreshes every list (Requests' too).
export const useCrs = (pid: string | undefined) =>
  useQuery({
    queryKey: ["crs", pid, "all"],
    queryFn: () => fetchCrs(pid ?? ""),
    enabled: Boolean(pid),
    refetchInterval: (query) =>
      query.state.data?.some((row) => row.stage.state === "running") ? LIST_POLL_MS : false,
  });

export function useCreateCr(pid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ key, ...body }: Schemas["CrIn"] & { key: string }) => createCr(pid, body, key),
    // A suggestion used is marked used, and a ticket with a CR stops waiting: read both again too.
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["crs", pid] }),
        client.invalidateQueries({ queryKey: suggestionsKey(pid) }),
        client.invalidateQueries({ queryKey: ticketsKey(pid) }),
      ]),
  });
}

/** A CR; idle for an empty ID (a caller with no CR, e.g. Home's directory). */
export function useCr(id: string) {
  return useQuery({
    queryKey: crKey(id),
    queryFn: () => fetchCr(id),
    enabled: id !== "",
    // LOGIQ's run, PROTOLAB's simulation: whatever the stage says is running.
    refetchInterval: (query) => {
      const data = query.state.data;
      return data?.run.state === "running" || data?.stage.state === "running" ? POLL_MS : false;
    },
  });
}

/** Read every tab again when the CR moves on (a new status or card version). */
export function useRefreshOnChange(id: string, revision: string | undefined) {
  const client = useQueryClient();
  const last = useRef(revision);
  useEffect(() => {
    if (revision === undefined || last.current === revision) return;
    const first = last.current === undefined;
    last.current = revision;
    if (!first) void client.invalidateQueries({ queryKey: ["cr-tab", id] });
  }, [client, id, revision]);
}

const part = <T>(id: string, name: string, fn: (id: string) => Promise<T>) =>
  ({ queryKey: ["cr-tab", id, name], queryFn: () => fn(id) }) as const;

export const useForYou = (id: string) => useQuery(part(id, "for-you", fetchForYou));
/** Idle for an empty ID (Home's composer mentions, with no CR yet). */
export const useConversation = (id: string) =>
  useQuery({ ...part(id, "conversation", fetchConversation), enabled: id !== "" });
export const usePeopleOnCr = (id: string) => useQuery(part(id, "people", fetchPeople));
export const useRisk = (id: string) => useQuery(part(id, "risk", fetchRisk));
export const useTimeline = (id: string) => useQuery(part(id, "timeline", fetchTimeline));
export const useTimelineSteps = (id: string) =>
  useQuery(part(id, "timeline-steps", fetchTimelineSteps));
/** One call's input and output (admins only), read when its dialog opens. A finished call never
 * changes, so it's read once; one still running is read again each time the dialog opens. */
export const useCallDetail = (id: string, run: string) =>
  useQuery({
    queryKey: ["cr-tab", id, "call", run],
    queryFn: () => fetchCallDetail(id, run),
    staleTime: (q) => (q.state.data?.call.outcome ? Infinity : 0),
  });
export const useBehaviour = (id: string) =>
  useQuery({ ...part(id, "behaviour", fetchBehaviour), retry: false });
export const useExpense = (id: string) =>
  useQuery({ ...part(id, "expense", fetchExpense), retry: false });

/** Impact, polled while the stage explores (ADR 0007 §6), and after a retry while `retry` still
 * waits for it to move (bounded: see retryState). `status` is the CR's, which ends the wait. */
export function useImpact(
  id: string,
  retry: { wait: RetryWait | null; status: string | undefined } = { wait: null, status: undefined },
) {
  return useQuery({
    ...part(id, "impact", fetchImpact),
    refetchInterval: (query) => {
      const data = query.state.data;
      if (data?.state === "exploring") return POLL_MS;
      const now = data && {
        signature: signatureOf(data),
        status: retry.status,
        at: query.state.dataUpdatedAt,
      };
      return now && retryState(retry.wait, now) === "waiting" ? POLL_MS : false;
    },
  });
}

export const useExamples = (pid: string | undefined) =>
  useQuery({
    queryKey: ["examples", pid],
    queryFn: () => fetchExamples(pid ?? ""),
    enabled: Boolean(pid),
  });

/** The engine, on demand. The last results stay on screen while a new run is in flight or failed. */
export function useSimulation(pid: string, runs: { example_id: string; rules: Rules }[]) {
  return useQuery({
    queryKey: ["simulation", pid, runs],
    queryFn: () => runSimulation(pid, runs),
    enabled: runs.length > 0,
    placeholderData: keepPreviousData,
    retry: false,
  });
}

/** Every project's inbox (the inbox page and the answer view, whose links come from anywhere), or
 * one project's (the bell); `null` is idle, waiting for a project. ["inbox"] prefixes both keys, so
 * invalidating it refreshes every one. */
export const useInbox = (projectId?: string | null) =>
  useQuery({
    queryKey: projectId ? [...INBOX, projectId] : INBOX,
    queryFn: () => fetchInbox(projectId ?? undefined),
    enabled: projectId !== null,
  });

/** The signed-in person's ID, matched through the people list (the session carries the login). */
export function useMe(): string | null {
  const identity = useIdentity();
  const people = usePeople();
  return people.data?.find((p) => p.login === identity?.user)?.id ?? null;
}

/** After any answer or action, read the CR, its tabs and the inbox again. */
function useRefresh(crId: string | undefined) {
  const client = useQueryClient();
  return () =>
    Promise.all([
      crId ? client.invalidateQueries({ queryKey: crKey(crId) }) : null,
      crId ? client.invalidateQueries({ queryKey: ["cr-tab", crId] }) : null,
      client.invalidateQueries({ queryKey: INBOX }),
    ]);
}

export function useAnswer(questionId: string, crId: string | undefined) {
  const refresh = useRefresh(crId);
  return useMutation({
    mutationFn: (body: AnswerBody) => answerQuestion(questionId, body),
    onSuccess: refresh,
  });
}

export function useResolve(questionId: string, crId: string) {
  const refresh = useRefresh(crId);
  return useMutation({
    mutationFn: (body: AnswerBody) => resolveQuestion(questionId, body),
    onSuccess: refresh,
  });
}

/** Remind the people asked each question given (a group's, at once), then read the CR again. */
export function useRemind(crId: string) {
  const refresh = useRefresh(crId);
  return useMutation({
    mutationFn: (ids: string[]) => Promise.all(ids.map(remindQuestion)),
    onSuccess: refresh,
  });
}

export function useSuggestReroute(questionId: string) {
  return useMutation({ mutationFn: (text: string) => suggestReroute(questionId, text) });
}

export function useReroute(crId: string) {
  const refresh = useRefresh(crId);
  return useMutation({ mutationFn: () => rerouteCr(crId), onSuccess: refresh });
}

export function useRetry(crId: string) {
  const refresh = useRefresh(crId);
  return useMutation({ mutationFn: () => retryCr(crId), onSuccess: refresh });
}

/** Stop LOGIQ. It answers once the job has stopped, with the CR on hold, which shows at once; the
 * tabs are read again, and the CR too when it failed (a 403 or 409 means it moved on). */
export function useCancelCr(crId: string) {
  const client = useQueryClient();
  const refresh = useRefresh(crId);
  return useMutation({
    mutationFn: () => cancelCr(crId),
    onSuccess: (cr) => {
      client.setQueryData(crKey(crId), cr);
    },
    onSettled: refresh,
  });
}

/** Save an edit (or the same text, to run it as written); the CR is read again before it settles,
 * so the header shows the run that started. */
export function useEditCr(crId: string) {
  const refresh = useRefresh(crId);
  return useMutation({ mutationFn: (text: string) => editCr(crId, text), onSettled: refresh });
}

export function usePostMessage(crId: string) {
  const refresh = useRefresh(crId);
  return useMutation({
    mutationFn: (body: Schemas["ReplyIn"]) => postMessage(crId, body),
    onSuccess: refresh,
  });
}

/** Ask a department or a person (ADR 0010 §2, ADR 0014 §5). A 409 means it moved on: the card is
 * read again either way. */
export function useAskDepartment(questionId: string, crId: string | undefined) {
  const refresh = useRefresh(crId);
  return useMutation({
    mutationFn: (body: Schemas["AskIn"]) => askDepartment(questionId, body),
    onSettled: refresh,
  });
}

/** Assign a department's question to someone in it (ADR 0014 §3); the card is read again either way. */
export function useAssign(questionId: string, crId: string | undefined) {
  const refresh = useRefresh(crId);
  return useMutation({
    mutationFn: (personId: string) => assignQuestion(questionId, { person_id: personId }),
    onSettled: refresh,
  });
}

const approveKey = (crId: string) => ["approve", crId] as const;

/** The caller's own Approve is in flight (seeded or simulated): the stage shows PACTIQ building. */
export const useApproving = (crId: string) => useIsMutating({ mutationKey: approveKey(crId) }) > 0;

export function useApprove(crId: string) {
  const refresh = useRefresh(crId);
  return useMutation({
    mutationKey: approveKey(crId),
    mutationFn: (fingerprint: string) => approveBehaviour(crId, fingerprint),
    // A 409 means the behaviour moved on: read it again, so the new version shows.
    onSettled: refresh,
  });
}

/** Approve a simulated behaviour; either way, read the CR, its tabs (the simulation among them) and
 * the contract again: a success built one, and a 409 means what was approved moved on. */
export function useApproveSimulation(crId: string) {
  const client = useQueryClient();
  const refresh = useRefresh(crId);
  return useMutation({
    mutationKey: approveKey(crId),
    mutationFn: (body: Schemas["ApprovalIn"]) => approveSimulation(crId, body),
    onSettled: () =>
      Promise.all([refresh(), client.invalidateQueries({ queryKey: contractKey(crId) })]),
  });
}

/** Archive or unarchive (the requester's): the answer is the CR, shown at once; then every list and
 * tab is read again, since the request moves between lists and its questions pause or resume. */
export function useArchive(crId: string, projectId: string, undo = false) {
  const client = useQueryClient();
  const refresh = useRefresh(crId);
  return useMutation({
    mutationFn: () => (undo ? unarchiveCr(crId) : archiveCr(crId)),
    onSuccess: (cr) => {
      client.setQueryData(crKey(crId), cr);
    },
    onSettled: () =>
      Promise.all([refresh(), client.invalidateQueries({ queryKey: ["crs", projectId] })]),
  });
}

/** Impact with Explore again and Retry (retry_cr): the button stays pending until a poll shows the
 * stage moving, and the wait ends, saying why, when the request fails (the API's reason, e.g. a 409
 * once the CR's status isn't explorable), the CR's status changes, or RETRY_POLLS polls pass. */
export function useImpactRetry(id: string, status: string | undefined) {
  const [wait, setWait] = useState<RetryWait | null>(null);
  const impact = useImpact(id, { wait, status });
  const retry = useRetry(id);
  const data = impact.data;
  const now = data && { signature: signatureOf(data), status, at: impact.dataUpdatedAt };
  const state = now ? retryState(wait, now) : "none";
  const label = statusOf(status ?? "").label.toLowerCase();
  return {
    impact,
    retry: {
      pending: retry.isPending || state === "waiting",
      error: retry.isError ? messageOf(retry.error) : retryNote(state, label),
      onPress: () => {
        if (!now) return;
        const from = { ...now, at: Date.now() };
        retry.mutate(undefined, {
          onSuccess: () => {
            setWait(from);
          },
        });
      },
    },
  };
}
