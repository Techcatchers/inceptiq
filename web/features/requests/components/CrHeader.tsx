"use client";

// The CR's header: its ID, project, who raised it and when, and the risk badge at the end of that line;
// the departments and people its questions go straight to, when any were mentioned on Home (ADR 0010 §4,
// ADR 0014); that the requester
// approved it alone, when no department was involved (ADR 0014 §4); the title (the page's h1) and, on a
// follow-up, the contract it changes (ADR 0015, LineageLine); the
// request in full with the read-only reason as its caption, or its editor in place (ADR 0008 §6); then
// the stage bar (the cr-stage-cta design), which replaced the status chip and the action
// slot. All of it from get_cr. Run changes (stopping, saved) are announced once, politely.
import { useCurrentProject } from "@/features/profile/hooks";
import { useIdentity } from "@/lib/auth/identity";
import { formatExact, formatRelative } from "@/lib/dates";
import { AtSign, Building2 } from "@/ui/icons";
import { RiskBadge } from "@/ui/risk-badge";
import type { TabId } from "../helpers";
import { useMe } from "../hooks";
import { andList } from "../question-words";
import { showsLock, showsRequest } from "../run";
import type { Cr } from "../schemas";
import { CR_TITLE_ID, type RunControl } from "../useRunControl";
import { ApprovedAlone } from "./ApprovedAlone";
import { LineageLine } from "./LineageLine";
import { LockLine } from "./LockLine";
import { RequestEditor } from "./RequestEditor";
import { RequestPanel } from "./RequestPanel";
import { StageBar } from "./StageBar";

export function CrHeader({ cr, ctl, tab }: { cr: Cr; ctl: RunControl; tab: TabId }) {
  const { projects } = useCurrentProject();
  const me = useMe();
  const admin = useIdentity()?.role === "admin";
  const projectName = projects.find((p) => p.id === cr.project_id)?.name;
  const lock = showsLock(cr, me, admin);
  const straightTo = [
    ...cr.auto_route_departments.map((d) => d.name),
    ...cr.auto_route_people.map((p) => p.display_name),
  ];
  const ToIcon = cr.auto_route_people.length > 0 ? AtSign : Building2;
  return (
    <header className="grid gap-3">
      <div className="grid gap-2">
        <p className="text-meta text-ink-muted leading-relaxed">
          <span translate="no" className="text-mono text-ink font-mono font-medium">
            {cr.id}
          </span>
          {projectName && <> · {projectName}</>} · raised by {cr.owner.display_name} ·{" "}
          <time
            dateTime={cr.created_at}
            title={formatExact(cr.created_at)}
            className="whitespace-nowrap"
          >
            {formatRelative(cr.created_at)}
          </time>
          {cr.risk && (
            <span className="ml-2 inline-block align-[0.0625rem]">
              <RiskBadge
                level={cr.risk.level}
                label={cr.risk.label}
                provisional={cr.risk.phase === "provisional"}
              />
            </span>
          )}
        </p>
        {straightTo.length > 0 && (
          <p className="text-meta text-ink-muted flex items-start gap-1.5">
            <ToIcon aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
            Questions go straight to {andList(straightTo)}
          </p>
        )}
        {cr.approved_alone && <ApprovedAlone alone={cr.approved_alone} />}
        <h1 id={CR_TITLE_ID} tabIndex={-1} className="text-headline font-semibold text-balance">
          {cr.title}
        </h1>
        <LineageLine follows={cr.follows} />
      </div>
      {ctl.editing ? (
        <RequestEditor ctl={ctl} />
      ) : showsRequest(cr) ? (
        <RequestPanel cr={cr} lock={lock} />
      ) : (
        lock && cr.run.edit_locked_at && <LockLine at={cr.run.edit_locked_at} />
      )}
      <StageBar cr={cr} ctl={ctl} tab={tab} projectName={projectName} />
      <p role="status" className="sr-only">
        {ctl.announce}
      </p>
    </header>
  );
}
