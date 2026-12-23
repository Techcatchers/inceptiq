"use client";

// One system on a two-run row: an article card, its kind icon,
// name (h4), roles and, at the right, its verdict mark ("Runs differ on 1 case", "Close call · asked
// as D3" linking to its close-call card); its source on one meta line; then three hairline-ruled
// blocks on one 4.5rem label column: Picked (PickBlock), Today and After (the shown run's lines, as
// the API sends `systems[]`), and Change (ChangeBlock); then View sandbox code, for everyone, with
// the shown run selected. Under 40rem the labels stack above their content.
import { useState } from "react";
import { commitTitle } from "@/features/contract/helpers";
import { AgreementMark } from "@/ui/agreement-mark";
import { Card } from "@/ui/card";
import { Code, Database, Layers, type LucideIcon } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { RoleChip } from "@/ui/role-chip";
import { useSimulateView } from "../context";
import { afterLabel, codeRuns, sourceLine } from "../helpers";
import type { Pick } from "../pick-schemas";
import type { System } from "../schemas";
import { isEvaluating } from "../evaluating";
import { closeCallId, isOpenCall, shownRun, systemMark, systemRowId } from "../two-runs";
import { ChangeBlock } from "./ChangeBlock";
import { PickBlock } from "./PickBlock";
import { ProvisionalNote } from "./ProvisionalNote";
import { SandboxCode } from "./SandboxCode";
import { SystemLines } from "./SystemLines";
import { BLOCK, BLOCK_LABEL as LABEL, SystemBlock as Block } from "./SystemBlock";

const ICONS: Record<System["kind"], LucideIcon> = {
  code: Code,
  planning: Layers,
  database: Database,
};

/** The rule block: Today and After, as the shown run's lines (the API's `systems[]`). */
function rule(p: { system: System; pick: Pick; after: string; evaluating: boolean }) {
  const { system, pick, evaluating } = p;
  const consumer = system.roles.includes("consumer");
  const until = isOpenCall(pick) && pick.question ? pick.question.label : null;
  return (
    <dl className={BLOCK}>
      <dt className={LABEL}>
        Today
        {evaluating && (
          <span className="mt-1 block font-normal">
            <ProvisionalNote short />
          </span>
        )}
      </dt>
      <dd className="max-w-[72ch]">
        <SystemLines items={system.today} empty="Not stated for this run." />
      </dd>
      <dt className={LABEL}>{p.after}</dt>
      <dd className="max-w-[72ch]">
        <SystemLines
          items={system.after}
          empty={consumer ? "No change suggested." : "Not stated for this run."}
        />
        {until && (
          <span className="text-meta text-ink-muted block">
            Not decided: it waits for {until}. Until then the flow and the change follow Run{" "}
            {shownRun(pick)}&apos;s reading.
          </span>
        )}
      </dd>
    </dl>
  );
}

export function SystemCard({ system, pick }: { system: System; pick: Pick }) {
  const { sim } = useSimulateView();
  const Icon = ICONS[system.kind];
  const mark = systemMark(sim, pick);
  const runs = codeRuns(sim, system.id);
  const [at, setAt] = useState(() =>
    Math.max(
      runs.findIndex((r) => r.index + 1 === shownRun(pick)),
      0,
    ),
  );
  const heading = systemRowId(system.id);
  // While the evaluator scores, every block but the source depends on the pick (§12.15).
  const evaluating = isEvaluating(sim);
  return (
    <article aria-labelledby={heading}>
      <Card>
        <div className="px-card-x pt-card-y grid gap-1 pb-3">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <Icon aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
            <h4
              id={heading}
              tabIndex={-1}
              className="focus-visible:outline-accent scroll-mt-19 rounded-sm font-semibold outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
            >
              {system.label}
            </h4>
            {system.roles.map((r) => (
              <RoleChip key={r} role={r} />
            ))}
            <span className="ml-auto">
              <AgreementMark agreement={mark.mark}>
                {isOpenCall(pick) && !evaluating ? (
                  <TextLink href={`#${closeCallId(system.id)}`}>{mark.text}</TextLink>
                ) : (
                  mark.text
                )}
              </AgreementMark>
            </span>
          </div>
          <code
            translate="no"
            className="text-meta text-ink-muted min-w-0 truncate font-mono"
            title={commitTitle(system.commit)}
          >
            {sourceLine(system)}
          </code>
          {evaluating && <ProvisionalNote />}
        </div>
        <Block label="Picked" provisional={evaluating}>
          <PickBlock pick={pick} />
        </Block>
        {rule({ system, pick, after: afterLabel(sim), evaluating })}
        <Block label="Change" provisional={evaluating}>
          <ChangeBlock system={system} pick={pick} />
        </Block>
        <SandboxCode system={system} runs={runs} at={at} onPick={setAt} />
      </Card>
    </article>
  );
}
