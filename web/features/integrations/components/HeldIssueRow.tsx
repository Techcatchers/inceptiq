"use client";

// One issue waiting for an owner: the key, linked out to Jira, and its
// summary; who reported it; and, for admins, "This is", which opens the anchored person picker.
// Once a person is saved the row says it's releasing, then released with its CR (or no longer
// waiting, if the API names no CR); if the next check didn't take it, it's held again and says so. On phones the button drops under the text, at touch height.
import { formatClock } from "@/lib/dates";
import { Ticket } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { StatusLabel } from "@/ui/status-label";
import type { Person } from "@/features/profile/api";
import type { HeldIssue } from "../api";
import { pluginName } from "../helpers";
import { crHref } from "@/features/requests/helpers";
import type { Release, Released } from "../tickets-helpers";
import { PersonPicker } from "./PersonPicker";

interface Props {
  issue: HeldIssue;
  release: Release | undefined;
  /** The API's record that a check made a CR from it (once it left the held list). */
  released: Released | null;
  plugin: string;
  /** The project's name. */
  project: string;
  /** Admins say who a reporter is; everyone else sees the row read-only. */
  canLink: boolean;
  people: Person[];
  open: boolean;
  onOpen: (open: boolean) => void;
  onSaved: (person: Person) => void;
}

const at = (iso: string) => <time dateTime={iso}>{formatClock(iso)}</time>;

interface State {
  release?: Release;
  released: Released | null;
  system: string;
}

function meta(issue: HeldIssue, { release, released, system }: State) {
  const name = issue.reporter_name ?? "someone unknown";
  if (release?.state === "left" && released) {
    return (
      <>
        {name} in {system} is {release.person} · request made at {at(released.at)}
      </>
    );
  }
  if (release?.state === "releasing" || release?.state === "left") {
    return (
      <>
        Saved: {name} in {system} is {release.person} · {at(release.at)}.
        {release.state === "releasing" && " It becomes their request within 30 s."}
      </>
    );
  }
  return (
    <>
      Reported by <b className="text-ink font-medium">{name}</b> in {system}
      {issue.held_since && <> · held since {at(issue.held_since)}</>}
    </>
  );
}

/** Releasing, released (with its CR), or no longer waiting, as an icon and words; nothing while held. */
function releaseLabel({ release, released }: Omit<State, "system">) {
  if (release?.state === "releasing") {
    return <StatusLabel tone="waiting">Releasing at the next check</StatusLabel>;
  }
  if (release?.state !== "left") return null;
  if (!released) return <StatusLabel tone="idle">No longer waiting</StatusLabel>;
  return (
    <StatusLabel tone="ok">
      Released
      {released.cr_id && (
        <>
          {" · "}
          <TextLink href={crHref(released.cr_id, "conversation")} className="font-mono">
            <span translate="no">{released.cr_id}</span>
          </TextLink>
        </>
      )}
    </StatusLabel>
  );
}

export function HeldIssueRow(props: Props) {
  const { issue, release, released, plugin, open, onOpen } = props;
  const system = pluginName(plugin);
  const label = releaseLabel({ release, released });
  const account = issue.reporter_account;
  // Only admins say who a reporter is, and only while the issue is held (not after a save).
  const linkable = props.canLink && account !== null && label === null;

  return (
    <li className="border-hairline grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-3 gap-y-2 py-3 not-first:border-t sm:grid-cols-[auto_minmax(0,1fr)_auto]">
      <Ticket aria-hidden="true" className="text-ink-muted mt-0.5 size-4" />
      <span className="grid min-w-0 gap-0.5">
        <span className="[overflow-wrap:anywhere]">
          <TextLink
            external
            href={issue.url}
            label={`${issue.key} (opens in ${system})`}
            className="font-mono"
          >
            <span translate="no">{issue.key}</span>
          </TextLink>{" "}
          {issue.summary}
        </span>
        <span className="text-meta text-ink-muted">
          {meta(issue, { release, released, system })}
        </span>
        {release?.state === "stuck" && (
          <span className="text-meta text-ink-muted">
            Not released yet: the next check didn&apos;t pick it up. Try again later or check the
            filter.
          </span>
        )}
      </span>
      <span className="col-start-2 flex sm:col-start-3 sm:justify-end">
        {label}
        {linkable && (
          <PersonPicker
            issue={issue}
            account={account}
            people={props.people}
            plugin={plugin}
            project={props.project}
            open={open}
            onOpen={onOpen}
            onSaved={props.onSaved}
          />
        )}
      </span>
    </li>
  );
}
