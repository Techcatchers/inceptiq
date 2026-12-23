"use client";

// Sync now and Re-index for one source (ADR 0017 §4), and their one polite line: only the last
// action's state ("Queuing…", its error, or "Queued: 7 models sync in turn…"), the other one reset
// as it starts, so a stale result never sits beside a new one. Both read the sources again after.
import { useState } from "react";
import { count, nounsOf } from "@/features/integrations/helpers";
import { useSyncNow } from "@/features/integrations/hooks";
import { messageOf } from "@/lib/api/client";
import { useReindex, useSourcesChanged } from "./hooks";
import type { KbSource } from "./schemas";

export function useHealthActions(projectId: string, source: KbSource) {
  const c = source.connection;
  const sync = useSyncNow(projectId, c.id);
  const reindex = useReindex(projectId, c.id);
  const changed = useSourcesChanged(projectId);
  const [done, setDone] = useState<string | null>(null);
  const [last, setLast] = useState<"sync" | "reindex" | null>(null);
  const queued = ({ queued: q, already }: { queued: string[]; already: string[] }) => {
    setDone(
      `Queued: ${count(q.length + already.length, nounsOf(c.plugin_id))} sync in turn. This page follows them.`,
    );
    void changed();
  };
  const start = (which: "sync" | "reindex") => {
    (which === "sync" ? reindex : sync).reset();
    setDone(null);
    setLast(which);
  };
  const action = last === "sync" ? sync : last === "reindex" ? reindex : null;
  let status = "";
  if (action?.isPending) status = "Queuing…";
  else if (action?.error) status = messageOf(action.error);
  else if (done) status = done;
  return {
    status,
    syncing: sync.isPending,
    reindexing: reindex.isPending,
    runSync: () => {
      start("sync");
      sync.mutate(
        source.resources.map((r) => r.ref),
        { onSuccess: queued },
      );
    },
    runReindex: () => {
      start("reindex");
      reindex.mutate(undefined, { onSuccess: queued });
    },
  };
}
