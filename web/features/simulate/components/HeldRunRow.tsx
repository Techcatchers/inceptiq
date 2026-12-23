// One run on the didn't-hold card: "Run 1 workhorse · Didn't finish" (`Ban` in warning) or "· Ran"
// (`CircleCheck`, ink-muted), then what happened in one sentence and its meta line. The class name and
// the object are the only technical words, in mono; never an exception's message or a trace.
import { Ban, CircleCheck } from "@/ui/icons";
import type { RunRow } from "../run-failed";

export function HeldRunRow({ n, model, row }: { n: number; model: string; row: RunRow }) {
  const ran = row.status === "Ran";
  const Icon = ran ? CircleCheck : Ban;
  return (
    <li className="border-hairline grid grid-cols-[1.25rem_minmax(0,1fr)] gap-x-2 gap-y-1 border-t py-3 first:border-t-0 first:pt-0">
      <Icon
        aria-hidden="true"
        className={ran ? "text-ink-muted mt-0.5 size-4" : "text-warning mt-0.5 size-4"}
      />
      <div className="grid min-w-0 gap-1">
        <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
          <strong className="font-semibold">Run {n}</strong>
          <code translate="no" className="text-meta text-ink-muted font-mono">
            {model}
          </code>
          <span className="font-medium">· {row.status}</span>
        </p>
        {row.sentence && <p className="max-w-[62ch]">{row.sentence}</p>}
        {row.meta.length > 0 && (
          <p className="text-meta text-ink-muted">
            {row.meta.map((m, i) => (
              <span key={i}>
                {i > 0 && " · "}
                {m.text}
                {m.text && m.code && " "}
                {m.code && (
                  <code translate="no" className="font-mono">
                    {m.code}
                  </code>
                )}
              </span>
            ))}
          </p>
        )}
      </div>
    </li>
  );
}
