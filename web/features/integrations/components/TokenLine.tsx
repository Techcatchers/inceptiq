// The connection page's account line for a row connected by a pasted token (ADR 0019 §11): who set
// the token and when, relative, with the exact time on hover.
import { formatExact, formatRelative } from "@/lib/dates";
import type { Project } from "@/features/profile/api";
import { usePeople } from "@/features/profile/hooks";
import type { Connection } from "../api";
import { personName } from "../helpers";
import { tokenAccount, tokenCopy } from "../token-helpers";

/** "Connected with a personal access token · Organization kestrel-co · set by Sofia, 2 days ago". */
export function TokenLine({
  connection: c,
  project,
}: {
  connection: Connection;
  project: Project;
}) {
  const people = usePeople().data ?? [];
  const copy = tokenCopy(c.plugin_id);
  const account = tokenAccount(c);
  // Admins read who set the token; everyone else, who connected it (they aren't sent `credentials`).
  const set = c.credentials?.secrets_set;
  const by = set
    ? { lead: "set", who: set.by, at: set.at }
    : { lead: "connected", who: c.created_by, at: c.created_at };
  return (
    <>
      Connected with a {copy?.secret.label.toLowerCase()}
      {account && (
        <>
          {` · ${copy?.account.label ?? ""} `}
          <strong translate="no" className="text-ink font-semibold">
            {account}
          </strong>
        </>
      )}
      {` · ${by.lead} by ${personName(people, by.who)}, `}
      <time dateTime={by.at} title={formatExact(by.at)}>
        {formatRelative(by.at)}
      </time>
      {` · used by everyone in ${project.name}`}
    </>
  );
}
