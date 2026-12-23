"use client";

// Show runs (DESIGN.md): a detail row on surface with the record's fields and their field provenance
// (a field of the proposed structure is "proposed · generated"), an After table per system × run with
// differences from run 1 underlined, then Edit a copy (into Try your own), or Remove for a kept row.
// A row read from a connected source has no Edit a copy: a kept record reaches the next frame's
// model, and rows never may (the server refuses one too).
// Record values are untrusted: shown as text.
import { Button } from "@/ui/button";
import { PenLine } from "@/ui/icons";
import { useSimulateView } from "../context";
import { isKept, isRead } from "../helpers";
import type { Scenario } from "../schemas";
import { RecordFields } from "./RecordFields";
import { RemoveKept } from "./RemoveKept";
import { RunsTable } from "./RunsTable";

export function ScenarioRunsRow({ id, scenario: s }: { id: string; scenario: Scenario }) {
  const { sim, running, openTry, edit } = useSimulateView();
  const record = s.record ?? {};
  return (
    <tr id={id} className="bg-surface border-hairline border-b max-sm:block">
      <td colSpan={5} className="px-card-x py-4 max-sm:block">
        <div className="tablet:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)] grid grid-cols-[minmax(0,1fr)] gap-4">
          <RecordFields scenario={s} />
          <RunsTable scenario={s} />
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          {isKept(s) && edit ? (
            <RemoveKept scenario={s} />
          ) : (
            sim.record_schema &&
            s.record &&
            !isRead(s) &&
            !running && (
              <Button
                variant="secondary"
                onPress={() => {
                  openTry({ id: s.id, record });
                }}
              >
                <PenLine aria-hidden="true" />
                Edit a copy
              </Button>
            )
          )}
          <p className="text-meta text-ink-muted max-w-[72ch]">
            Differences from run 1 are underlined. Fields marked “proposed · generated” belong to
            the proposed structure: no real data exists for them yet.
          </p>
        </div>
      </td>
    </tr>
  );
}
