"use client";

// The Approve card's note on a signed contract's cases (the change-this design, screen
// 13): the left-out note's dashed look with FileText, shown only when a case it signed changes. What
// changes, the not explained first (amber, with "Check it before you approve"), then the explained
// ones with what explains them, the cases left out, and See the cases. One per baseline version with
// a change (`changedOf`).
import { andList } from "@/features/requests/question-words";
import { TextButton } from "@/ui/button";
import { CircleMinus, FileText, PenLine, TriangleAlert } from "@/ui/icons";
import { changedOf, leftOutWords, type Baseline } from "../inherited";
import { ExplainedBy } from "./ExplainedBy";

const ICON = "mt-0.5 size-3.5 shrink-0";

/** The explained changes, grouped by what explains them: "I-03 and I-05 change because of D5." */
function byReason(b: Baseline) {
  const groups = new Map<string, { names: string[]; ids: string[] }>();
  for (const s of b.explained) {
    const names = s.inherited.explained_by;
    const key = names.join("|");
    const g = groups.get(key) ?? { names, ids: [] };
    g.ids.push(s.id);
    groups.set(key, g);
  }
  return [...groups.entries()];
}

export function InheritedNote({ baseline: b }: { baseline: Baseline }) {
  const changed = changedOf(b).length;
  const unexplained = b.unexplained.map((s) => s.id);
  const many = unexplained.length > 1;
  return (
    <div className="border-border-strong flex items-start gap-3 rounded-md border border-dashed p-3">
      <FileText aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
      <div className="grid max-w-[62ch] gap-2">
        <p>
          <strong className="font-semibold">
            {changed} {changed === 1 ? "scenario" : "scenarios"} {b.cr} signed{" "}
            {changed === 1 ? "changes" : "change"}.
          </strong>{" "}
          Approving accepts{" "}
          {changed === 1 ? "it" : changed === 2 ? "both" : `all ${String(changed)}`}
          {b.signedBy.length
            ? `, and ${andList(b.signedBy)}, who signed ${b.cr}, sign this contract too.`
            : `. ${b.cr} was approved by its requester alone, so nobody signs for it here.`}
        </p>
        <ul className="grid gap-1">
          {unexplained.length > 0 && (
            <li className="text-warning flex items-start gap-1.5">
              <TriangleAlert aria-hidden="true" className={ICON} />
              <span>
                <strong className="font-medium">
                  {andList(unexplained)} {many ? "change" : "changes"} and nothing in this request
                  explains {many ? "them" : "it"}.
                </strong>{" "}
                <span className="text-ink">Check {many ? "them" : "it"} before you approve.</span>
              </span>
            </li>
          )}
          {byReason(b).map(([key, g]) => (
            <li key={key} className="flex items-start gap-1.5">
              <PenLine aria-hidden="true" className={ICON} />
              <span>
                {andList(g.ids)} {g.ids.length > 1 ? "change" : "changes"} because of{" "}
                <ExplainedBy names={g.names} />.
              </span>
            </li>
          ))}
          {b.leftOut.map((x) => {
            const why = leftOutWords(x.reason);
            return (
              <li key={x.signed_id} className="flex items-start gap-1.5">
                <CircleMinus aria-hidden="true" className={ICON} />
                <span>
                  {x.signed_id} is left out
                  {why.field ? (
                    <>
                      : the new record has no{" "}
                      <code translate="no" className="font-mono">
                        {why.field}
                      </code>
                      .
                    </>
                  ) : (
                    `. ${why.text}`
                  )}{" "}
                  It&apos;s named on the contract.
                </span>
              </li>
            );
          })}
        </ul>
        <TextButton
          aria-label={`See the cases from ${b.name}`}
          onPress={() => {
            document.getElementById(b.anchor)?.focus();
          }}
        >
          See the cases
        </TextButton>
      </div>
    </div>
  );
}
