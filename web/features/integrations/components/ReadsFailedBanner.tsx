"use client";

// The last background read of one or more repos or models failed (ADR 0002 §7): how many, each reason
// in the API's fixed words, when, and the ways on: "Change <models>" for admins, and "Try again" for
// anyone who may sync (admins and editors), unless the connection itself can't read. The connection's
// own health stays in the header; this is about what it read.
import { messageOf } from "@/lib/api/client";
import { useCanEdit } from "@/lib/auth/can";
import { formatClock } from "@/lib/dates";
import { Banner } from "@/ui/banner";
import { Button, ButtonLink } from "@/ui/button";
import type { Connection } from "../api";
import { connectHref, nounsOf } from "../helpers";
import { useSyncNow } from "../hooks";
import { canRead, failures, retryLabel } from "../reads";

export function ReadsFailedBanner({
  connection: c,
  projectId,
}: {
  connection: Connection;
  projectId: string;
}) {
  const canChange = useCanEdit("Integration");
  const canSync = useCanEdit("Sync");
  const sync = useSyncNow(projectId, c.id);
  const failed = failures(c);
  if (!failed) return null;
  const retry = canSync && canRead(c);
  const many = failed.reasons.length > 1;
  return (
    <Banner
      tone="warning"
      title={failed.title}
      actions={
        (canChange || retry) && (
          <>
            {canChange && (
              <ButtonLink variant="secondary" href={connectHref(c.plugin_id, "scope")}>
                Change {nounsOf(c.plugin_id).many}
              </ButtonLink>
            )}
            {retry && (
              <Button
                variant="secondary"
                // Not isDisabled: that would drop keyboard focus while it runs.
                onPress={() => {
                  if (!sync.isPending) sync.mutate(failed.rows.map((r) => r.ref));
                }}
              >
                {retryLabel(c.plugin_id)}
              </Button>
            )}
            <span role="status" className="text-meta text-ink-muted">
              {sync.isPending && "Queuing…"}
              {sync.isError && `Not queued: ${messageOf(sync.error)}`}
            </span>
          </>
        )
      }
    >
      {many ? (
        <ul className="grid gap-1">
          {failed.reasons.map((r) => (
            <li key={r.text}>
              <span className="font-medium">{r.names.join(", ")}:</span> {r.text}
            </li>
          ))}
        </ul>
      ) : (
        <p>{failed.reasons[0]?.text}</p>
      )}
      {failed.at && (
        <p className="text-meta text-ink-muted">
          Tried at <time dateTime={failed.at}>{formatClock(failed.at)}</time>.
        </p>
      )}
    </Banner>
  );
}
