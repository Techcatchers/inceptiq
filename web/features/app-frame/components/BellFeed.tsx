"use client";

// The bell's open feed: the questions routed to you in the tab's project and your follow-up notices,
// grouped by request (bell.ts), with "See all" only when questions wait (`/inbox/` stays questions
// only). It shows the skeleton until both lists settle, so notices never pop in under the questions.
// Open means shown: every unseen notice listed is marked seen, which clears the trigger's dot. A
// notices error is its own line; the questions still show.
import { useState } from "react";
import type { NoticeItem } from "@/features/requests/notice-schemas";
import type { InboxItem } from "@/features/requests/schemas";
import { useMarkSeen, useNoticeHolds } from "@/features/requests/useNotices";
import { Info } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { bellGroups, feedState } from "../bell";
import { BellSkeleton } from "./Bell.skeleton";
import { BellGroup } from "./BellGroup";

type Props = {
  project: { name: string } | null;
  needsChoice: boolean;
  loading: boolean;
  questions: InboxItem[];
  notices: NoticeItem[];
  /** Each list's error message, when it failed to load. */
  errors: { inbox: string | null; notices: string | null };
  close: () => void;
};

/** The feed's heading (focus lands here when the last row leaves), and "See all" with questions. */
function head(project: Props["project"], questions: boolean, close: () => void) {
  return (
    <div className="border-hairline flex items-center justify-between gap-3 border-b px-4 py-3">
      <div className="grid min-w-0">
        <h2
          tabIndex={-1}
          className="text-body focus-visible:outline-accent rounded-sm font-semibold outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          Updates
        </h2>
        {project && <p className="text-meta text-ink-muted truncate">In {project.name}</p>}
      </div>
      {questions && (
        <TextLink href="/inbox/" onPress={close}>
          See all
        </TextLink>
      )}
    </div>
  );
}

function choose(close: () => void) {
  return (
    <div className="grid gap-1 px-4 py-4">
      <p>Choose a project on Home to see its updates.</p>
      <TextLink href="/?choose=project" onPress={close} className="w-fit">
        Choose a project
      </TextLink>
    </div>
  );
}

const alert = (text: string) => (
  <p role="alert" className="text-meta text-danger px-4 py-3">
    {text}
  </p>
);

function nothing(project: Props["project"]) {
  return (
    <div className="grid gap-1 px-4 py-4">
      <p className="font-medium">Nothing waiting for you</p>
      <p className="text-meta text-ink-muted">
        Questions and sign-offs routed to you{project && ` in ${project.name}`} show up here the
        moment they&apos;re asked, and so does news of a change to a contract you raised or signed.
      </p>
    </div>
  );
}

export function BellFeed(props: Props) {
  const { project, needsChoice, loading, questions, notices, errors, close } = props;
  const [said, say] = useState("");
  const unseen = notices.filter((n) => !n.notice.seen).map((n) => n.notice.id);
  useMarkSeen(loading ? [] : unseen);
  const { gone } = useNoticeHolds().holds;
  const groups = bellGroups(
    questions,
    notices.filter((n) => !gone.includes(n.notice.id)),
  );
  const state = feedState({ needsChoice, loading, groups: groups.length, failed: errors });
  return (
    <>
      {head(project, questions.length > 0, close)}
      {state === "choose" && choose(close)}
      {state === "loading" && <BellSkeleton />}
      {errors.inbox && alert(`Updates didn't load: ${errors.inbox}`)}
      {state === "empty" && nothing(project)}
      {state === "list" && (
        <ul>
          {groups.map((group) => (
            <BellGroup key={group.cr} group={group} close={close} onSay={say} />
          ))}
        </ul>
      )}
      {state !== "loading" && errors.notices && alert(`Notices didn't load: ${errors.notices}`)}
      <p className="border-hairline text-meta text-ink-muted flex gap-2 border-t px-4 py-3">
        <Info aria-hidden="true" className="mt-px size-3.5 shrink-0" />
        Only changes of state appear here. Low and Medium risk go into a daily digest.
      </p>
      <p role="status" className="sr-only">
        {said}
      </p>
    </>
  );
}
