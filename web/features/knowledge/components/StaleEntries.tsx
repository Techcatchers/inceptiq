"use client";

// Stale entries (ADR 0017 §4): what a source still holds for objects out of the scope, or in it but
// unreadable now, and Purge, confirmed in place. Purge removes their entries, links and chunks only;
// the scope never changes, and the next read that works stores them again.
import { useRef, useState } from "react";
import { nounsOf } from "@/features/integrations/helpers";
import { messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { ConfirmInPlace } from "@/ui/confirm-in-place";
import { purgeQuestion } from "../health";
import { plural } from "../helpers";
import { usePurge } from "../hooks";
import type { KbSource, KbStale, PurgeOut } from "../schemas";
import { Ago } from "./Ago";
import { InlineError } from "./InlineError";

/** One stale object: its entries, when they were last read, and why they're stale. */
const staleItem = (s: KbStale) => (
  <li key={s.object}>
    <strong className="font-semibold">{s.object}:</strong> {plural(s.nodes, "entry", "entries")}{" "}
    from its last read that worked
    {s.read_at && (
      <>
        , <Ago at={s.read_at} />
      </>
    )}
    .{" "}
    {s.why === "unreadable"
      ? "It can't be read now, but these stay searchable and LOGIQ can still read them until they're purged or it reads again."
      : "It's out of the scope now; these stay until they're purged."}
  </li>
);

export function StaleEntries({
  projectId,
  source,
  onPurged,
}: {
  projectId: string;
  source: KbSource;
  onPurged: (out: PurgeOut) => void;
}) {
  const purge = usePurge(projectId, source.connection.id);
  const [asking, setAsking] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const stale = source.stale;
  if (stale.length === 0) return null;
  const entries = stale.reduce((n, s) => n + s.nodes, 0);
  return (
    <Card>
      <CardHeader className="justify-between">
        <CardTitle>Stale entries</CardTitle>
        <p className="text-meta text-ink-muted">{plural(entries, "entry", "entries")}</p>
      </CardHeader>
      <CardBody>
        <ul className="grid max-w-[64ch] gap-2">{stale.map(staleItem)}</ul>
        <InlineError message={purge.isError ? messageOf(purge.error) : null} />
      </CardBody>
      <CardFooter>
        {asking ? (
          <ConfirmInPlace
            message={
              <>
                <strong className="font-semibold">
                  {purgeQuestion(stale, nounsOf(source.connection.plugin_id))}
                </strong>{" "}
                They leave the knowledge base and LOGIQ stops reading them. The next read that works
                stores them again.
              </>
            }
            cancelLabel="Keep them"
            confirmLabel={`Purge ${plural(entries, "entry", "entries")}`}
            returnFocusTo={trigger}
            onCancel={() => {
              setAsking(false);
            }}
            onConfirm={() => {
              setAsking(false);
              // Exactly the objects the question named, never "every stale one" by default.
              purge.mutate(
                stale.map((s) => s.object),
                { onSuccess: onPurged },
              );
            }}
          />
        ) : (
          <>
            <p className="text-meta text-ink-muted">
              Decisions and signed contracts that cite them keep their citations.
            </p>
            <Button
              ref={trigger}
              variant="secondary"
              isPending={purge.isPending}
              onPress={() => {
                setAsking(true);
              }}
            >
              {purge.isPending ? "Purging…" : `Purge ${plural(entries, "entry", "entries")}`}
            </Button>
          </>
        )}
      </CardFooter>
    </Card>
  );
}
