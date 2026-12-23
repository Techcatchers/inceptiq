"use client";

// The person dialog's footer: Cancel and Add person or Save changes, with Remove from the project at
// the left on Edit. Remove confirms in place, saying what it does to the departments they sign off
// for; the dialog's close hides meanwhile.
import { useRef } from "react";
import { Button } from "@/ui/button";
import { ConfirmInPlace } from "@/ui/confirm-in-place";
import { ModalFooter } from "@/ui/modal";
import type { BusinessUser } from "../api";
import { firstName, removeConsequences, userName } from "../helpers";

interface Props {
  editing: BusinessUser | null;
  users: BusinessUser[];
  project: string;
  busy: boolean;
  removing: boolean;
  confirming: boolean;
  onConfirming: (on: boolean) => void;
  onRemove: () => void;
}

export function PersonDialogFooter({ editing, users, project, busy, ...remove }: Props) {
  const removeButton = useRef<HTMLButtonElement>(null);
  if (remove.confirming && editing) {
    const name = userName(editing);
    return (
      <ModalFooter>
        <ConfirmInPlace
          message={
            <>
              <b className="font-semibold">
                Remove {name} from {project}?
              </b>{" "}
              Answers and signatures already given stay on their requests.{" "}
              {removeConsequences(editing, users).join(" ")}
            </>
          }
          cancelLabel="Cancel"
          confirmLabel={remove.removing ? "Removing…" : `Remove ${firstName(name)}`}
          onConfirm={remove.onRemove}
          onCancel={() => {
            remove.onConfirming(false);
          }}
          returnFocusTo={removeButton}
        />
      </ModalFooter>
    );
  }
  const saving = editing ? "Saving…" : "Adding…";
  return (
    <ModalFooter>
      {editing && (
        <Button
          ref={removeButton}
          variant="ghost"
          className="mr-auto"
          isDisabled={busy}
          onPress={() => {
            remove.onConfirming(true);
          }}
        >
          Remove from {project}
        </Button>
      )}
      <Button variant="ghost" slot="close" isDisabled={busy}>
        Cancel
      </Button>
      <Button type="submit" variant="primary" isPending={busy}>
        {busy ? saving : editing ? "Save changes" : "Add person"}
      </Button>
    </ModalFooter>
  );
}
