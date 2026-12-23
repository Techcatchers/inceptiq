// The decisions a behaviour is built from: label, what was decided, and who decided it, or the request
// it was reused from. A decision the requester stated shows the stated line under it, with nobody in
// the who column, and a closing line says those count for this request until approved (ADR 0010 §3).
import type { Behaviour } from "../engine-schemas";
import { andList } from "../question-words";
import { StatedLine } from "./StatedLine";

export function DecisionList({ decisions }: { decisions: Behaviour["decisions"] }) {
  const stated = decisions.filter((d) => d.decision.awaiting).map((d) => d.label);
  return (
    <>
      <ul className="grid">
        {decisions.map(({ label, decision }) => (
          <li
            key={label}
            className="border-hairline grid grid-cols-[2.5rem_minmax(0,1fr)] gap-x-2 gap-y-0.5 border-b py-2 last:border-b-0 sm:grid-cols-[2.5rem_minmax(0,1fr)_auto]"
          >
            <span className="text-mono font-mono font-medium">{label}</span>
            <span className="grid gap-0.5">
              {decision.value}
              {decision.awaiting && (
                <StatedLine decision={{ ...decision, awaiting: decision.awaiting }} />
              )}
            </span>
            <span className="text-meta text-ink-muted col-start-2 sm:col-start-3">
              {decision.awaiting
                ? ""
                : decision.reused_from
                  ? `Reused · ${decision.id}`
                  : (decision.by?.display_name ?? decision.id)}
            </span>
          </li>
        ))}
      </ul>
      {stated.length > 0 && (
        <p className="text-meta text-ink-muted">
          {andList(stated)} {stated.length > 1 ? "count" : "counts"} for this request now.{" "}
          {stated.length > 1 ? "Their departments approve them" : "Its department approves it"}{" "}
          before the contract is final.
        </p>
      )}
    </>
  );
}
