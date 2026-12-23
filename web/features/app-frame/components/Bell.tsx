"use client";

// The bell (approved app frame and screen 6): the questions
// routed to you in the tab's project (one project's, grouped by request), and your
// follow-up notices (ADR 0015 §13), in BellFeed. The number on the accent counts questions waiting
// only; an unseen notice shows the same badge with no number, and only while nothing is waiting. The
// trigger's name says both (never colour alone). Low and Medium risk go into a daily digest. With no
// project chosen yet it shows no mark and points to Home's picker.
import { useCurrentProject } from "@/features/profile/hooks";
import { useInbox } from "@/features/requests/hooks";
import { useNotices } from "@/features/requests/useNotices";
import { messageOf } from "@/lib/api/client";
import { Bell as BellIcon } from "@/ui/icons";
import { Popover } from "@/ui/popover";
import { bellBadge, bellName } from "../bell";
import { BellFeed } from "./BellFeed";

/** The count badge, or the same badge with no number (a 2px card ring, so it reads on the hover
 * fill). Decorative: the trigger's name says it. */
function mark(badge: ReturnType<typeof bellBadge>) {
  if (badge === null) return null;
  if (badge === "dot")
    return (
      <span
        aria-hidden="true"
        className="bg-accent ring-card absolute top-1.75 right-1.75 size-2 rounded-full ring-2"
      />
    );
  return (
    <span
      aria-hidden="true"
      className="text-tag bg-accent text-card absolute top-0.5 right-0.5 grid h-4.5 min-w-4.5 place-items-center rounded-full px-1 tabular-nums"
    >
      {badge}
    </span>
  );
}

export function Bell() {
  const { project, pending, needsChoice } = useCurrentProject();
  const pid = project?.id ?? null;
  const inbox = useInbox(pid);
  const notices = useNotices(pid);
  const questions = project ? (inbox.data ?? []) : [];
  const listed = project ? (notices.data ?? []) : [];
  const fresh = listed.filter((n) => !n.notice.seen).length;
  const loading = pending || (project !== null && (inbox.isPending || notices.isPending));
  return (
    <Popover
      label={bellName(project?.name ?? null, questions.length, fresh)}
      trigger={
        <>
          <BellIcon aria-hidden="true" className="size-4" />
          {mark(bellBadge(questions.length, fresh))}
        </>
      }
    >
      {(close) => (
        <BellFeed
          project={project}
          needsChoice={needsChoice}
          loading={loading}
          questions={questions}
          notices={listed}
          errors={{
            inbox: inbox.isError ? messageOf(inbox.error) : null,
            notices: notices.isError ? messageOf(notices.error) : null,
          }}
          close={close}
        />
      )}
    </Popover>
  );
}
