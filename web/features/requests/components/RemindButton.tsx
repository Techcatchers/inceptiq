// "Remind Priya" on the owner's waiting list: a manual reminder (ADR 0004 §10 row 1: reminders aren't
// scheduled yet), named for the person so a list of buttons reads on its own.
import { Button } from "@/ui/button";
import { Bell } from "@/ui/icons";
import { firstName } from "../helpers";

export function RemindButton({
  name,
  pending,
  onPress,
}: {
  name: string;
  pending: boolean;
  onPress: () => void;
}) {
  return (
    <Button variant="ghost" isPending={pending} onPress={onPress} className="ml-auto shrink-0">
      <Bell aria-hidden="true" />
      Remind {firstName(name)}
    </Button>
  );
}
