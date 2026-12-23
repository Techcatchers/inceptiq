// One of the stage's buttons, in the look the tab on screen gives it (`lookOf`). "open" is a link (to
// the tab and anchor that commits the step, the Contract page, or another CR); the rest are buttons
// that act here: Stop LOGIQ, Try again, Edit request, Run again as written and Unarchive. Under 40rem
// it's full width at the touch height.
import { Button, ButtonLink } from "@/ui/button";
import { CircleStop, Pencil, Play, RefreshCw, RotateCcw, type LucideIcon } from "@/ui/icons";
import { hrefOf, type Look } from "../stage";
import type { StageAction } from "../stage-schemas";

const ICON: Partial<Record<StageAction["kind"], LucideIcon>> = {
  stop: CircleStop,
  retry: RotateCcw,
  edit: Pencil,
  run_again: Play,
  rerun_simulation: RefreshCw,
};

const PHONE = "max-sm:h-11 max-sm:w-full";

export function StageButton({
  crId,
  action,
  label,
  look,
  onPress,
  pending,
  autoFocus,
}: {
  crId: string;
  action: StageAction;
  /** Its words on this tab (`labelOf`). */
  label: string;
  look: Look;
  onPress?: () => void;
  pending?: boolean;
  autoFocus?: boolean;
}) {
  if (action.kind === "open")
    return (
      <ButtonLink variant={look} href={hrefOf(crId, action)} className={PHONE}>
        {label}
      </ButtonLink>
    );
  const Icon = ICON[action.kind];
  return (
    <Button
      variant={look}
      className={PHONE}
      isPending={pending}
      autoFocus={autoFocus}
      onPress={onPress}
    >
      {Icon && <Icon aria-hidden="true" />}
      {label}
    </Button>
  );
}
