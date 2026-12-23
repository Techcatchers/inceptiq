// Supersede's choice (ADR 0017 §5): the later confirmed decisions on the same key, the only ones that
// can replace it, as option rows; or, with none, why it can't be superseded.
import type { Ref } from "react";
import { Breakable } from "@/ui/breakable";
import { OptionGroup, OptionRow } from "@/ui/option-group";
import { byLine } from "../decisions";
import type { KbDecision, KbDecisionRow } from "../schemas";
import { Ago } from "./Ago";
import { InlineError } from "./InlineError";

const key = (text: string) => (
  <code translate="no" className="text-mono font-mono">
    <Breakable text={text} />
  </code>
);

export function SupersedeChoice({
  listRef,
  decision,
  candidates,
  value,
  onChange,
  error,
}: {
  /** The options' box: the first radio takes the focus when Supersede is pressed with none chosen. */
  listRef: Ref<HTMLDivElement>;
  decision: KbDecision;
  candidates: KbDecisionRow[];
  value: string | null;
  onChange: (id: string) => void;
  error: string | null;
}) {
  const d = decision.decision;
  if (candidates.length === 0)
    return <p>No later decision on {key(d.key)} can replace it. Retire it instead.</p>;
  return (
    <div className="grid gap-2">
      <p>
        Choose the later decision on {key(d.key)} that replaces it. Only a later answer on the same
        key can.
      </p>
      <p aria-hidden="true" className="font-medium">
        Replaced by
      </p>
      <div ref={listRef}>
        <OptionGroup label="Replaced by" value={value} onChange={onChange}>
          {candidates.map((c) => (
            <OptionRow
              key={c.id}
              value={c.id}
              title={c.value}
              detail={
                <>
                  {[c.id, byLine(c), c.cr ? `in ${c.cr}` : null].filter(Boolean).join(" · ")} ·{" "}
                  <Ago at={c.at} />
                </>
              }
            />
          ))}
        </OptionGroup>
      </div>
      <InlineError message={error} />
      <p className="text-meta text-ink-muted">
        {d.id} then reads Superseded by {value ?? "the one you choose"}, and requests reuse it from
        now on. Signed contracts keep {d.id}.
      </p>
    </div>
  );
}
