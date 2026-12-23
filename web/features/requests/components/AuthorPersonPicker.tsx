"use client";

// The author question's person choice: ui/picker in single
// mode, anchored under the "Yes" row, listing the profile's people the API offered. Its button reads
// "Choose who" until someone is chosen, then "Change".
import { Button } from "@/ui/button";
import { Picker, type PickerItem } from "@/ui/picker";

interface Props {
  /** The API's member options, as picker rows (the ID is the option to send). */
  items: PickerItem[];
  chosen: PickerItem | null;
  open: boolean;
  onOpen: (open: boolean) => void;
  onChoose: (optionId: string) => void;
  phone?: boolean;
}

export function AuthorPersonPicker({ items, chosen, open, onOpen, onChoose, phone }: Props) {
  return (
    <Picker
      mode="single"
      placement="bottom start"
      isOpen={open}
      onOpenChange={onOpen}
      trigger={
        <Button variant="secondary" className={phone ? "h-touch" : undefined}>
          {chosen ? "Change" : "Choose who"}{" "}
          <span className="sr-only">
            {chosen ? "who they are in the profile" : "they are in the profile"}
          </span>
        </Button>
      }
      title="Who are they in the profile?"
      filterLabel="Filter people"
      groups={[{ label: "People in the profile", items }]}
      defaultChosen={chosen?.id ?? null}
      confirmLabel={(item) => (item ? `Choose ${item.name.split(" ")[0] ?? item.name}` : "Choose")}
      onConfirm={(item) => {
        onChoose(item.id);
        onOpen(false);
      }}
    />
  );
}
