// The current step's mark (DESIGN.md, The CR stage), from the API's `mark`: shapes and icons, never
// colour alone. Your turn is a ringed dot; running spins (motion-safe); waiting is a clock; didn't
// finish, or a simulation that didn't hold, a warning triangle; a stopped run a stop circle, a closed or archived request a minus
// circle, a rejected one a cross; done a check. Decorative: the words beside it say the same.
import { cn } from "@/ui/cn";
import {
  CircleCheck,
  CircleMinus,
  CircleStop,
  CircleX,
  Clock,
  LoaderCircle,
  TriangleAlert,
  type LucideIcon,
} from "@/ui/icons";
import type { CrStage } from "../stage-schemas";

type Mark = CrStage["mark"];

/** Each mark but your turn (drawn below): its icon, and any class beyond the box. */
const ICONS: Record<Exclude<Mark, "turn">, [LucideIcon, string]> = {
  running: [LoaderCircle, "motion-safe:animate-spin"],
  waiting: [Clock, ""],
  failed: [TriangleAlert, "text-warning"],
  unheld: [TriangleAlert, "text-warning"],
  done: [CircleCheck, "text-success"],
  stopped_run: [CircleStop, ""],
  closed: [CircleMinus, ""],
  rejected: [CircleX, ""],
};

/** `size`: "md" is the track's 1rem, "sm" the row's 0.875rem. */
export function StageIcon({ stage, size = "md" }: { stage: CrStage; size?: "md" | "sm" }) {
  const box = size === "md" ? "size-4" : "size-3.5";
  if (stage.mark !== "turn") {
    const [Icon, extra] = ICONS[stage.mark];
    return <Icon aria-hidden="true" className={cn(box, "shrink-0", extra)} />;
  }
  return (
    <span
      aria-hidden="true"
      className={cn(box, "border-ink grid shrink-0 place-items-center rounded-full border-2")}
    >
      <span className={cn("bg-ink rounded-full", size === "md" ? "size-1.5" : "size-1.25")} />
    </span>
  );
}
