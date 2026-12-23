// One run's code gates on one system, the Evaluation table's first row:
// "4 of 4 passed" with Show the checks, one line per check in plain words; a failed gate is a finding
// row in code's words, and the evaluator never saw that run for the system. Gates, not scores.
import { Ban, CircleCheck, CircleDashed } from "@/ui/icons";
import type { RunSystem } from "../pick-schemas";
import { checkWords } from "../eval-words";

export function CodeChecks({ run, label }: { run: RunSystem | undefined; label: string }) {
  if (!run?.checks.length)
    return (
      <p className="text-meta text-ink-muted inline-flex items-center gap-1.5">
        <CircleDashed aria-hidden="true" className="size-3.5" />
        Its logic for {label} didn&apos;t come back
      </p>
    );
  const passed = run.checks.filter((c) => c.ok).length;
  const failed = run.checks.filter((c) => !c.ok);
  return (
    <div className="grid gap-2">
      <p className="text-meta inline-flex items-center gap-1.5">
        <CircleCheck aria-hidden="true" className="text-success size-3.5" />
        {passed} of {run.checks.length} passed
      </p>
      {failed.map((c) => (
        <p
          key={c.check}
          className="bg-surface border-hairline flex items-start gap-2 rounded-md border px-3 py-2"
        >
          <Ban aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
          <span className="min-w-0">
            {run.ok ? (
              c.detail
            ) : (
              <>
                <strong className="font-semibold">Refused: out for {label}.</strong> {c.detail}. The
                evaluator didn&apos;t see this run for {label}.
              </>
            )}
          </span>
        </p>
      ))}
      <details className="text-meta">
        <summary className="text-ink-muted hover:text-ink min-h-6 cursor-pointer">
          Show the checks
        </summary>
        <ul className="mt-1 grid gap-0.5">
          {run.checks.map((c) => (
            <li key={c.check} className="flex items-center gap-1.5">
              {c.ok ? (
                <CircleCheck aria-hidden="true" className="text-success size-3.5 shrink-0" />
              ) : (
                <Ban aria-hidden="true" className="text-ink-muted size-3.5 shrink-0" />
              )}
              <span>
                {checkWords(c.check)}
                <span className="sr-only">{c.ok ? ": passed" : ": failed"}</span>
              </span>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
