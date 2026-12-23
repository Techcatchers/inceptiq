"use client";

// "Ask a department or person" (ADR 0014 §5), the requester's
// link at the question card's foot: ui/picker in single mode, anchored to the link and opening
// upward. Departments with someone in the project say who signs off; people say their departments.
// The proposed department is chosen and tagged Suggested. Ask sends `{department_id}` (its sign-off
// people are asked) or `{person_id}` (they're asked, and sign the request themselves). A failed Ask
// keeps the choice and says why.
import { useState } from "react";
import { ApiError, messageOf } from "@/lib/api/client";
import { TextButton } from "@/ui/button";
import { Picker, type PickerItem } from "@/ui/picker";
import { departmentsLine, signsOffLine, useDirectory } from "../directory";
import { firstName, names } from "../helpers";
import { useAskDepartment } from "../hooks";
import { notWaiting } from "../question-words";
import type { Question } from "../schemas";

type Props = {
  question: Question;
  crId: string;
  owner: string | undefined;
  /** The proposed department is preselected (not on the requester's own question). */
  suggest: boolean;
  onAsked?: (said: string) => void;
};

/** Why Ask failed. A 409 means it isn't waiting on the requester any more: said from the question
 * as read again (who answered, when), never the raw detail. */
function failure(error: unknown, question: Question, owner: string | undefined): string {
  if (error instanceof ApiError && error.status === 409) return notWaiting(question, owner);
  return `Not asked: ${messageOf(error)} Your choice is kept.`;
}

export function AskPicker({ question, crId, owner, suggest, onAsked }: Props) {
  const [open, setOpen] = useState(false);
  const directory = useDirectory(crId).data;
  const ask = useAskDepartment(question.id, crId);
  const suggested = suggest ? (question.department?.id ?? null) : null;
  const departments: PickerItem[] = (directory?.departments ?? []).map((d) => ({
    id: d.id,
    name: d.name,
    meta: signsOffLine(d),
    kind: "department",
    tag: d.id === suggested ? "Suggested" : undefined,
  }));
  const people: PickerItem[] = (directory?.people ?? [])
    .filter((p) => p.id !== owner)
    .map((p) => ({
      id: p.id,
      name: p.display_name,
      login: p.login,
      meta: departmentsLine(p),
      kind: "person",
    }));
  return (
    <Picker
      mode="single"
      placement="top start"
      isOpen={open}
      onOpenChange={(next) => {
        if (!next) ask.reset();
        setOpen(next);
      }}
      trigger={<TextButton className="underline">Ask a department or person</TextButton>}
      title="Ask a department or person"
      filterLabel="Filter departments and people"
      groups={[
        { label: "Departments", items: departments },
        { label: `People in ${directory?.project ?? "this project"}`, items: people },
      ]}
      defaultChosen={suggested}
      footerMeta={`A department asks its sign-off people. A person you ask signs ${crId} themselves.`}
      confirmLabel={(item) =>
        item ? `Ask ${item.kind === "person" ? firstName(item.name) : item.name}` : "Ask"
      }
      pending={ask.isPending}
      error={ask.isError ? failure(ask.error, question, owner) : null}
      onConfirm={(item) => {
        const body = item.kind === "person" ? { person_id: item.id } : { department_id: item.id };
        ask.mutate(body, {
          onSuccess: (q) => {
            setOpen(false);
            onAsked?.(
              `Asked ${names(q.routed_to.filter((p) => p.id !== owner))} about ${q.label}.`,
            );
          },
        });
      }}
    />
  );
}
