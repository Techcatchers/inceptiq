"use client";

// The health page's live checks (ADR 0017 §3, §4): Sync now (secondary, RefreshCw) reads every
// resource again, and the page follows the reads; Re-index (ghost, admins only) confirms in place,
// then reads and loads each one again even at the same commit or revision. One polite line beside
// them says what the last of them did.
import { useRef, useState } from "react";
import { nounsOf, pluginName } from "@/features/integrations/helpers";
import { Button } from "@/ui/button";
import { ConfirmInPlace } from "@/ui/confirm-in-place";
import { RefreshCw } from "@/ui/icons";
import type { KbSource } from "../schemas";
import { useHealthActions } from "../useHealthActions";

export function HealthActions({ projectId, source }: { projectId: string; source: KbSource }) {
  const c = source.connection;
  const actions = useHealthActions(projectId, source);
  const [asking, setAsking] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  return (
    <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
      <p role="status" className="text-meta text-ink-muted max-w-[40ch]">
        {actions.status}
      </p>
      {asking ? (
        <ConfirmInPlace
          message={
            <>
              <strong className="font-semibold">Re-index {pluginName(c.plugin_id)}?</strong> Every{" "}
              {nounsOf(c.plugin_id).one} is read and loaded again, even at the same commit.
            </>
          }
          cancelLabel="Keep it"
          confirmLabel="Re-index"
          returnFocusTo={trigger}
          onCancel={() => {
            setAsking(false);
          }}
          onConfirm={() => {
            setAsking(false);
            actions.runReindex();
          }}
        />
      ) : (
        <>
          <Button
            ref={trigger}
            variant="ghost"
            isDisabled={actions.reindexing}
            onPress={() => {
              setAsking(true);
            }}
          >
            Re-index
          </Button>
          <Button
            variant="secondary"
            isPending={actions.syncing}
            isDisabled={source.resources.length === 0}
            onPress={actions.runSync}
          >
            <RefreshCw aria-hidden="true" />
            Sync now
          </Button>
        </>
      )}
    </div>
  );
}
