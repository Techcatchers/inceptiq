"use client";

// Home for one project: the composer, what it can read, and Recent. With no system connected the
// composer is disabled, saying why (useBlocked).
// Then the suggestions (ADR 0009 §7): one fills the box and goes as `from_suggestion` until it's cleared.
// The departments and people mentioned in the box go as `auto_route_departments` and
// `auto_route_people` (ADR 0010 §4, ADR 0014). Attach fills the box from a waiting ticket and sends
// `ticket`, so the CR is that ticket's and a later sync finds it; the words stay the person's own, and
// removing the mark sends them with no ticket behind them. Arrived from Change this (`?follows=`), the box is
// seeded from that request and sends `follows` while its link chip stays (ADR 0015).
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useConnections } from "@/features/integrations/hooks";
import type { Project } from "@/features/profile/api";
import { messageOf } from "@/lib/api/client";
import { useCanEdit } from "@/lib/auth/can";
import { ErrorAlert } from "@/ui/error-alert";
import { TextLink } from "@/ui/link";
import { crHref } from "../helpers";
import { useCreateCr, useCrs } from "../hooks";
import type { Ticket } from "../ticket-schemas";
import type { Attach, Attached } from "../tickets";
import { useChangePrefill, type Follow } from "../useChangePrefill";
import type { Routes } from "../useMentions";
import { Composer } from "./Composer";
import { ReadsChips } from "./ReadsChips";
import { Recent } from "./Recent";
import { RecentSkeleton } from "./Recent.skeleton";
import { Suggestions } from "./Suggestions";

/** With no system connected, LOGIQ has nothing to read a request against, so
 * nothing can be sent: what to do, for whoever can connect one (admins), or whom to ask. Any
 * connection counts, as on the server (`create_cr`'s 409). Null until the connections are known (no
 * flash of the disabled box) or when the read failed: the server's 409 still guards a send. */
function useBlocked(projectId: string) {
  const connections = useConnections(projectId);
  const canConnect = useCanEdit("Integration");
  const rows = connections.data?.rows;
  if (!rows || rows.length > 0) return null;
  return canConnect ? (
    <>
      Connect a system so LOGIQ has something to read.{" "}
      <TextLink href="/integrations/">Open Integrations</TextLink>
    </>
  ) : (
    "Ask an admin to connect a system, so LOGIQ has something to read."
  );
}

/** Create the request, then open it; a failure keeps when it happened, for SendFailed. */
function useSend(projectId: string) {
  const router = useRouter();
  const create = useCreateCr(projectId);
  const [failedAt, setFailedAt] = useState<string | null>(null);
  const submit = (body: Parameters<typeof create.mutate>[0]) => {
    create.mutate(body, {
      onSuccess: ({ id }) => {
        router.push(crHref(id));
      },
      onError: () => {
        setFailedAt(new Date().toISOString());
      },
    });
  };
  return { create, failedAt, submit };
}

/** The ticket Attach chose: choosing one fills the box with the ticket's own words (`onFill`, which
 * keeps them editable) and marks the request as that ticket's until the mark is removed. A ticket
 * belongs to a project, so choosing another project drops it, as it drops the mentions; adjusted
 * while rendering, so no send carries the last project's ticket. */
function useAttach(projectId: string, onFill: (ticket: Ticket) => void): Attach {
  const [held, setHeld] = useState<{ project: string; ticket: Attached | null }>({
    project: projectId,
    ticket: null,
  });
  if (held.project !== projectId) setHeld({ project: projectId, ticket: null });
  return {
    ticket: held.project === projectId ? held.ticket : null,
    onChoose: (chosen) => {
      setHeld({ project: projectId, ticket: { system: chosen.system, key: chosen.key } });
      onFill(chosen);
    },
    onRemove: () => {
      setHeld({ project: projectId, ticket: null });
    },
  };
}

/** The failed send for SendFailed; while linked, a refusal is the send's and shows under the box
 * instead (FollowRefused), without a retry. */
const sendFailed = (error: unknown, at: string | null, follow: Follow) =>
  error && at && !(follow.link && follow.refusal) ? { error, at } : null;

export function ProjectHome({
  project,
  focusComposer = false,
}: {
  project: Project;
  /** Focus the composer on arrival: a project was just chosen in Home's ask. */
  focusComposer?: boolean;
}) {
  const projectId = project.id;
  const crs = useCrs(projectId);
  const { create, failedAt, submit } = useSend(projectId);
  const blocked = useBlocked(projectId);
  const [text, setText] = useState("");
  const [fromSuggestion, setFromSuggestion] = useState<string | null>(null);
  const [picks, setPicks] = useState(0);
  const fill = (filled: string) => {
    setText(filled);
    setPicks((n) => n + 1);
  };
  const change = useChangePrefill(fill);
  const follow = change.follow(create.error);
  const attach = useAttach(projectId, (ticket) => {
    fill(ticket.request);
    setFromSuggestion(null); // the words are the ticket's now, not a suggestion's
  });
  const pick = (picked: string, suggestionId: string) => {
    fill(picked);
    setFromSuggestion(suggestionId);
  };
  const send = (key: string, routes: Routes) => {
    submit({
      text: text.trim(),
      key,
      ...routes,
      ...(fromSuggestion && { from_suggestion: fromSuggestion }),
      ...(change.follows && { follows: change.follows }),
      ...(attach.ticket && { ticket: attach.ticket }),
    });
  };
  return (
    <>
      <Composer
        key={change.key}
        project={project}
        focusOnMount={focusComposer}
        text={text}
        onText={(next) => {
          setText(next);
          if (!next.trim()) setFromSuggestion(null);
        }}
        fromSuggestion={fromSuggestion}
        picks={picks}
        onSend={send}
        pending={create.isPending}
        error={sendFailed(create.error, failedAt, follow)}
        blocked={blocked}
        follow={follow}
        attach={attach}
      />
      <ReadsChips project={project} />
      {crs.isPending && <RecentSkeleton />}
      {crs.isError && (
        <ErrorAlert
          title="Recent requests didn't load"
          message={messageOf(crs.error)}
          onRetry={() => void crs.refetch()}
        >
          You can still send a new one.
        </ErrorAlert>
      )}
      {crs.data && crs.data.length > 0 && <Recent crs={crs.data} grouped initial={3} />}
      {/* With nothing connected there's nothing to suggest from. */}
      {crs.data && !blocked && (
        <Suggestions projectId={projectId} hasRequests={crs.data.length > 0} onPick={pick} />
      )}
    </>
  );
}
