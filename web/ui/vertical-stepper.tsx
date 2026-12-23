// A vertical stepper for a multi-step flow (approved Connect GitHub screen). Each step is done (a check),
// current (accent, aria-current), error (danger, an X) or to do. Below 55rem it collapses to one line,
// "Step 2 of 5 · On GitHub", to keep the flow's body first on a phone.
import { cn } from "./cn";
import { Check, X } from "./icons";

export type StepState = "done" | "current" | "error" | "todo";

export interface Step {
  title: string;
  hint: string;
  state: StepState;
}

const DOT: Record<StepState, string> = {
  done: "bg-surface-muted border-hairline text-success",
  current: "bg-accent border-accent text-card",
  error: "bg-danger-tint border-danger text-danger",
  todo: "bg-card border-border-strong text-ink-muted",
};

export function VerticalStepper({ label, steps }: { label: string; steps: Step[] }) {
  const index = Math.max(
    steps.findIndex((step) => step.state === "current" || step.state === "error"),
    0,
  );
  const active = steps[index];
  return (
    <>
      <ol aria-label={label} className="tablet:grid sticky top-4 hidden">
        {steps.map((step, i) => (
          <li
            key={step.title}
            aria-current={step.state === "current" || step.state === "error" ? "step" : undefined}
            className="[&:not(:last-child)]:before:bg-hairline relative grid grid-cols-[1.5rem_minmax(0,1fr)] gap-x-3 pb-4 [&:not(:last-child)]:before:absolute [&:not(:last-child)]:before:top-6.5 [&:not(:last-child)]:before:bottom-0.5 [&:not(:last-child)]:before:left-3 [&:not(:last-child)]:before:w-px"
          >
            <span
              className={cn(
                "text-tag row-span-2 grid size-6 place-items-center rounded-full border leading-none font-medium",
                DOT[step.state],
              )}
            >
              {step.state === "done" && <Check aria-hidden="true" className="size-3.5" />}
              {step.state === "error" && <X aria-hidden="true" className="size-3.5" />}
              {(step.state === "current" || step.state === "todo") && i + 1}
            </span>
            <span
              className={cn(
                "leading-6 font-medium",
                step.state === "todo"
                  ? "text-ink-muted"
                  : step.state === "error"
                    ? "text-danger"
                    : "text-ink",
              )}
            >
              {step.title}
              {step.state === "done" && <span className="sr-only">, done</span>}
              {step.state === "error" && <span className="sr-only">, failed</span>}
            </span>
            <span className="text-meta text-ink-subtle">{step.hint}</span>
          </li>
        ))}
      </ol>
      {active && (
        <p className="tablet:hidden text-meta text-ink-muted">
          Step {index + 1} of {steps.length} · {active.title}
          {active.state === "error" && " · failed"}
        </p>
      )}
    </>
  );
}
