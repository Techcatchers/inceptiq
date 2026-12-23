// The departments (and, in a reply, people) chosen in a picker, as chips: a building or an @, the
// name, and a remove button ("Remove Lena Brandt"). The host moves focus on after a removal, since the
// chip is gone.
import { IconButton } from "@/ui/button";
import { AtSign, Building2, X } from "@/ui/icons";

export interface Chip {
  id: string;
  name: string;
  kind: "department" | "person";
}

export function DepartmentChips({
  chips,
  onRemove,
}: {
  chips: Chip[];
  onRemove: (id: string) => void;
}) {
  return (
    <ul className="contents">
      {chips.map((chip) => {
        const Icon = chip.kind === "department" ? Building2 : AtSign;
        return (
          <li
            key={chip.id}
            className="bg-surface-muted text-meta text-ink inline-flex items-center gap-1 rounded-full py-0.5 pr-0.5 pl-2"
          >
            <Icon aria-hidden="true" className="text-ink-muted size-3.5" />
            {chip.name}
            <IconButton
              label={`Remove ${chip.name}`}
              icon={X}
              onPress={() => {
                onRemove(chip.id);
              }}
            />
          </li>
        );
      })}
    </ul>
  );
}
