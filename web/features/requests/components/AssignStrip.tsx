"use client";

// A sign-off person's strip on their department's question (ADR 0014 §3):
// "Finance's question. Answer it, or assign it to someone in Finance.", with Assign,
// which opens ui/picker anchored below it. It lists the department's other people with their sign-in;
// "Assign to Marcus" hands it over (`POST /api/questions/{id}/assign`). The options stay live: they
// may answer it themselves. A failed assign keeps the choice and says why.
import { useState } from "react";
import { messageOf } from "@/lib/api/client";
import { formatDayMonth } from "@/lib/dates";
import { Button } from "@/ui/button";
import { Picker, type PickerItem } from "@/ui/picker";
import { departmentOf, useDirectory, type PersonEntry } from "../directory";
import { firstName } from "../helpers";
import { useAssign, useMe } from "../hooks";
import { signerWords } from "../question-words";
import type { Question } from "../schemas";
import { RoutingStrip } from "./RoutingStrip";

type Props = {
  question: Question;
  crId: string | undefined;
  onAssigned?: (said: string) => void;
  phone?: boolean;
};

/** "Signs off for Finance · signed in 14 Nov", "Finance · not signed in yet". */
function personMeta(p: PersonEntry | undefined, dept: string, signs: boolean): string {
  const role = signs ? `Signs off for ${dept}` : dept;
  const seen = p?.last_seen_at
    ? `signed in ${formatDayMonth(p.last_seen_at)}`
    : "not signed in yet";
  return `${role} · ${seen}`;
}

export function AssignStrip({ question, crId, onAssigned, phone }: Props) {
  const me = useMe();
  const [open, setOpen] = useState(false);
  const directory = useDirectory(crId).data;
  const assign = useAssign(question.id, crId);
  const dept = departmentOf(directory, question);
  const name = question.department?.name ?? "your department";
  const signers = new Set(dept?.signers.map((p) => p.id));
  const items: PickerItem[] = (dept?.members ?? [])
    .filter((p) => p.id !== me)
    .map((p) => {
      const person = directory?.people.find((x) => x.id === p.id);
      return {
        id: p.id,
        name: p.display_name,
        login: person?.login,
        meta: personMeta(person, name, signers.has(p.id)),
        kind: "person",
      };
    });
  const w = signerWords(question, dept?.signers.filter((p) => p.id !== me) ?? []);
  return (
    <RoutingStrip
      phone={phone}
      icon={w.icon}
      title={w.title}
      meta={w.meta}
      actions={(by) => (
        <Picker
          mode="single"
          placement="bottom end"
          isOpen={open}
          onOpenChange={(next) => {
            if (!next) assign.reset();
            setOpen(next);
          }}
          trigger={
            <Button variant="secondary" aria-describedby={by}>
              Assign
            </Button>
          }
          title={`Assign ${question.label} to someone in ${name}`}
          filterLabel={`Filter people in ${name}`}
          groups={[{ label: `People in ${name}`, items }]}
          defaultChosen={question.assignee?.id ?? null}
          footerMeta={`They answer for ${name} and can sign ${crId ?? "the request"} for it. You can reassign it until it's answered.`}
          confirmLabel={(item) => (item ? `Assign to ${firstName(item.name)}` : "Assign")}
          pending={assign.isPending}
          error={assign.isError ? `Not assigned: ${messageOf(assign.error)}` : null}
          onConfirm={(item) => {
            assign.mutate(item.id, {
              onSuccess: () => {
                setOpen(false);
                onAssigned?.(
                  `Assigned ${question.label} to ${item.name}. ${firstName(item.name)} answers it for ${name}.`,
                );
              },
            });
          }}
        />
      )}
    />
  );
}
