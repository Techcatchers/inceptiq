"use client";

// The author-membership question's options (ADR 0007 §5):
// the API's one option per profile
// person folds into one "Yes, they're in the profile" row. Choosing it opens ui/picker anchored under
// the row, so the card never grows with the profile; the chosen person then shows in the row ("Yes:
// Kenji Watanabe", with Change). Then the two outside options. No Other (the API refuses free text
// for it) and no money line: it sets no rule. `value` is the option ID to send, or MEMBER_ROW while
// "Yes" is chosen without a person.
import { useState } from "react";
import { useOrg, usePeople } from "@/features/profile/hooks";
import { OptionGroup, OptionRow } from "@/ui/option-group";
import { MEMBER_PREFIX, possessive } from "../helpers";
import type { Question } from "../schemas";
import { AuthorPersonPicker } from "./AuthorPersonPicker";

const MEMBER_ROW = "__member";

const OUTSIDE: Record<string, { title: (org: string) => string; detail: string }> = {
  external_accountable: {
    title: (org) => `No: an outside contributor ${org} answers for`,
    detail: "Named on the request as an author. Nothing is routed to them.",
  },
  external_not_accountable: {
    title: (org) => `No, and not ${possessive(org)} to answer for`,
    detail: "Left out of owners and routing.",
  },
};

export function AuthorOptions({
  question,
  value,
  onChange,
  phone,
}: {
  question: Question;
  value: string | null;
  onChange: (value: string) => void;
  phone?: boolean;
}) {
  const people = usePeople().data;
  const org = useOrg().data?.name ?? "the org";
  const [open, setOpen] = useState(false);
  const members = question.options.filter((o) => o.id.startsWith(MEMBER_PREFIX));
  const others = question.options.filter((o) => !o.id.startsWith(MEMBER_PREFIX));
  const member = value === MEMBER_ROW || Boolean(value?.startsWith(MEMBER_PREFIX));
  const items = members.map((o) => {
    const person = people?.find((p) => `${MEMBER_PREFIX}${p.id}` === o.id);
    const name = person?.display_name ?? o.text;
    return { id: o.id, name, login: person?.login, meta: person?.login, kind: "person" as const };
  });
  const chosen = items.find((i) => i.id === value) ?? null;
  return (
    <OptionGroup
      label={question.text}
      value={member ? MEMBER_ROW : value}
      onChange={(next) => {
        if (next === MEMBER_ROW && !member) setOpen(true);
        onChange(next === MEMBER_ROW && member && value ? value : next);
      }}
    >
      {members.length > 0 && (
        <OptionRow
          value={MEMBER_ROW}
          title={chosen ? `Yes: ${chosen.name}` : "Yes, they're in the profile"}
          detail="They become Responsible for the code they wrote, and its questions can go to them."
        />
      )}
      {member && (
        <div className="pl-11">
          <AuthorPersonPicker
            items={items}
            chosen={chosen}
            open={open}
            onOpen={setOpen}
            onChoose={onChange}
            phone={phone}
          />
        </div>
      )}
      {others.map((o) => {
        const known = OUTSIDE[o.id];
        return (
          <OptionRow
            key={o.id}
            value={o.id}
            title={known ? known.title(org) : o.text}
            detail={known?.detail}
          />
        );
      })}
    </OptionGroup>
  );
}
