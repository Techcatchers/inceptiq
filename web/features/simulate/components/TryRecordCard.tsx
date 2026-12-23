"use client";

// Try your own record (DESIGN.md): "N of 10 kept" in the header; Add your own record opens the form
// (or Edit a copy from Show runs does); each tried record shows its result with agreement, and Keep
// this scenario stores it, which moves the fingerprint, so PROTOLAB runs again and the drafting card
// takes focus. While a contract is in sign-off, Keep confirms in place in the footer; Esc or Cancel
// returns focus to the row. Nothing tried is stored, nor put in the URL.
import { useRef, useState } from "react";
import { messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { Card, CardBody } from "@/ui/card";
import { Plus } from "@/ui/icons";
import { useSimulateView, type Tried } from "../context";
import { KEEP_CAP, keptCount, triedWords } from "../helpers";
import { useKeepFlow } from "../useKeepFlow";
import { KeepConfirm } from "./KeepConfirm";
import { TriedTable } from "./TriedTable";
import { TryHeader } from "./TryHeader";
import { TryRecordForm } from "./TryRecordForm";

const KEEPS = `Keep this scenario adds it to the scenarios and the contract, at most ${String(KEEP_CAP)} per request.`;
const INTRO = `Add a record, or edit a copy of one, and the sandbox runs every run's code on it in a few seconds. No model is called. A tried record is a what-if until you keep it: ${KEEPS}`;
/** Two runs, in Combined's Try section (its heading names it). */
const PICKED = `The result marks the picked run. Nothing is stored unless you keep it: ${KEEPS}`;

export function TryRecordCard({ untitled }: { untitled?: boolean }) {
  const { cr, sim, stale, running, tryForm, openTry, closeTry, say } = useSimulateView();
  const [all, setAll] = useState<Tried[]>([]);
  const labels = useRef(0);
  const opener = useRef<HTMLButtonElement>(null);
  const keep = useKeepFlow((t) => {
    setAll((now) => now.filter((x) => x.n !== t.n));
  });
  // Tried on this simulation only: a new run (after a keep, a decision or a re-run) clears them.
  const tried = all.filter((t) => t.simulationId === sim.id);
  const ran = (result: Omit<Tried, "n">) => {
    labels.current += 1;
    const t = { ...result, n: `Y${String(labels.current)}` };
    setAll((now) => [...now, t]);
    closeTry();
    say(triedWords(sim, t));
  };
  return (
    <Card>
      {!untitled && <TryHeader kept={keptCount(sim)} />}
      <CardBody className={untitled ? "pt-card-y" : undefined}>
        <p className="max-w-[68ch]">{untitled ? PICKED : INTRO}</p>
        {!sim.record_schema ? (
          <p className="text-meta text-ink-muted">
            This run didn&apos;t define a record, so there&apos;s nothing to fill in.
          </p>
        ) : stale || running ? (
          <p className="text-meta text-ink-muted">
            Try your own waits for PROTOLAB to finish a run.
          </p>
        ) : tryForm ? (
          <TryRecordForm
            key={tryForm.key}
            copy={tryForm.copy}
            onCancel={() => {
              closeTry();
              requestAnimationFrame(() => opener.current?.focus());
            }}
            onRan={ran}
          />
        ) : (
          <Button
            ref={opener}
            variant="secondary"
            className="justify-self-start"
            onPress={() => {
              openTry(null);
            }}
          >
            <Plus aria-hidden="true" />
            Add your own record
          </Button>
        )}
        {keep.error && (
          <p role="alert" className="text-danger">
            {messageOf(keep.error)}
          </p>
        )}
      </CardBody>
      {tried.length > 0 && <TriedTable tried={tried} keeping={keep.keeping} onKeep={keep.start} />}
      {keep.confirm && (
        <KeepConfirm
          tried={keep.confirm}
          version={cr.contract_version}
          returnTo={keep.returnTo}
          onCancel={keep.cancel}
          onConfirm={keep.go}
        />
      )}
    </Card>
  );
}
