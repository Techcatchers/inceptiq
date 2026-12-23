// The stage's track (DESIGN.md, The CR stage): Understand · Simulate · Approve · Contract, an ordered
// list with the current step `aria-current="step"` and each step's state in screen-reader text. Done
// steps carry a check and a solid join; the current one its state's mark, at 600 in ink, with a dashed
// join on; steps ahead a hollow ring. Below 40rem each mark stacks over its label, joined between marks.
import { cn } from "@/ui/cn";
import { CircleCheck } from "@/ui/icons";
import { STEP_NAME, stepWords } from "../stage";
import type { CrStage } from "../stage-schemas";
import { StageIcon } from "./StageIcon";

const STEP = cn(
  "relative flex min-w-0 items-center gap-2 leading-4",
  "after:ml-1 after:mr-3 after:min-w-3 after:flex-1 after:border-t after:content-[''] last:after:hidden",
  "max-sm:text-tag max-sm:flex-col max-sm:gap-1 max-sm:text-center",
  "max-sm:after:absolute max-sm:after:top-2 max-sm:after:right-[calc(-50%+0.875rem)] max-sm:after:left-[calc(50%+0.875rem)] max-sm:after:m-0 max-sm:after:min-w-0",
);

const LOOK = {
  done: "text-ink-muted font-medium after:border-ink-subtle",
  current: "text-ink font-semibold after:border-dashed after:border-border-strong",
  ahead: "text-ink-subtle font-normal after:border-dashed after:border-border-strong",
} as const;

export function StageTrack({ stage }: { stage: CrStage }) {
  return (
    <ol
      aria-label="Steps"
      className="text-meta border-hairline grid grid-cols-4 border-b px-4 py-3 max-sm:px-1"
    >
      {stage.steps.map((step) => (
        <li
          key={step.key}
          aria-current={step.state === "current" ? "step" : undefined}
          className={cn(STEP, LOOK[step.state])}
        >
          {step.state === "done" && (
            <CircleCheck aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
          )}
          {step.state === "current" && <StageIcon stage={stage} />}
          {step.state === "ahead" && (
            <span
              aria-hidden="true"
              className="border-border-strong size-4 shrink-0 rounded-full border"
            />
          )}
          <span className="whitespace-nowrap">{STEP_NAME[step.key]}</span>
          <span className="sr-only">, {stepWords(step, stage)}</span>
        </li>
      ))}
    </ol>
  );
}
