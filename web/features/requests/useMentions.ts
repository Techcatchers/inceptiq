"use client";

// The mentions of a reply box, or of Home's composer when there's no CR yet (ADR 0010 §2, ADR 0014 §5):
// departments and people the requester picked, at most 3, from ui/picker in `add` mode, and, in a
// reply, what each department's row does (" · asks D1 and D4": the questions a mention of it asks, the
// API's `mentionable`). A pick adds a chip; the chip is the mention, and "@le" in the text stays the
// person's own words, never parsed. Typing "@" opens the list, and a pick from it drops that bare "@"
// (a request's title is its first sentence); focus goes back to the text field.
import { useState, type RefObject } from "react";
import type { PickerGroup, PickerItem } from "@/ui/picker";
import { departmentsLine, signsOffLine, useDirectory, type DeptEntry } from "./directory";
import { andList } from "./question-words";
import { useConversation, useMe } from "./hooks";
import type { Question } from "./schemas";
import type { Chip } from "./components/DepartmentChips";

const CAP = 3;

/** What a new request sends (CrIn): the departments and the people mentioned, apart. */
export interface Routes {
  auto_route_departments: string[];
  auto_route_people: string[];
}

/** " · asks D1 and D4", from the questions a mention of the department asks. */
function asks(d: DeptEntry, mentionable: Question[]): string {
  const labels = mentionable.filter((q) => q.department?.id === d.id).map((q) => q.label);
  return labels.length > 0 ? ` · asks ${andList(labels)}` : "";
}

/** The picker's footer: the cap, how many are chosen, and that a person mentioned signs. */
function footerOf(count: number, crId?: string): string {
  if (count >= CAP) return `${String(CAP)} chosen: remove one to mention another`;
  const [one, signs] = crId ? ["reply", crId] : ["request", "this request"];
  return `Up to ${String(CAP)} in one ${one} · ${String(count)} chosen. A person you mention signs ${signs} themselves.`;
}

/** The picker's rows: the project's people (not the viewer) first, then its departments. */
function useGroups(crId?: string) {
  const me = useMe();
  const directory = useDirectory(crId).data;
  const questions = useConversation(crId ?? "").data?.flatMap((e) => e.questions) ?? [];
  // Each question once: Conversation repeats a question in every entry that mentions it.
  const mentionable = [
    ...new Map(questions.filter((q) => q.mentionable).map((q) => [q.id, q])).values(),
  ];
  const people: PickerItem<"person">[] = (directory?.people ?? [])
    .filter((p) => p.id !== me)
    .map((p) => ({
      id: p.id,
      name: p.display_name,
      login: p.login,
      meta: departmentsLine(p),
      kind: "person",
    }));
  const departments: PickerItem<"department">[] = (directory?.departments ?? []).map((d) => ({
    id: d.id,
    name: d.name,
    meta: `${signsOffLine(d)}${asks(d, mentionable)}`,
    kind: "department",
  }));
  const groups: PickerGroup<Chip["kind"]>[] = [
    { label: `People in ${directory?.project ?? "this project"}`, items: people },
    { label: "Departments", items: departments },
  ];
  return { groups, all: [...people, ...departments].map((i) => i.id) };
}

interface Options {
  /** A reply's CR; none for Home's composer, which lists the current project's directory. */
  crId?: string;
  /** Set the box's text: a pick from a typed "@" drops it. */
  onText: (next: string) => void;
  /** The chips it starts with: Change this's prefill (ADR 0015). */
  initial?: Chip[];
}

export function useMentions(
  field: RefObject<HTMLTextAreaElement | null>,
  { crId, onText, initial = [] }: Options,
) {
  const [chips, setChips] = useState<Chip[]>(initial);
  const [open, setOpen] = useState(false);
  const [fromAt, setFromAt] = useState(false);
  const [filter, setFilter] = useState("");
  const [said, setSaid] = useState("");
  const { groups, all } = useGroups(crId);
  const full = chips.length >= CAP;
  const taken = new Set(chips.map((c) => c.id));
  const show = (typed: string) => {
    setFilter(typed);
    setFromAt(true);
    setOpen(true);
  };
  const dropAt = () => {
    const text = field.current?.value ?? "";
    if (fromAt && text.endsWith("@")) onText(text.slice(0, -1));
  };
  return {
    chips,
    groups,
    open,
    filter,
    said,
    /** The text changed from `before` to `next`: a typed "@" opens the list, filtered by what follows. */
    typed: (before: string, next: string) => {
      const at = /(?:^|\s)@(\S*)$/.exec(next);
      if (at && next.length > before.length && next.endsWith("@")) show(at[1] ?? "");
    },
    /** The Mention button opens it with an empty filter. */
    setOpen: (next: boolean) => {
      if (next) {
        setFilter("");
        setFromAt(false);
      }
      setOpen(next);
    },
    /** After a pick, Esc or a click outside: a frame after the picker's own focus return, which goes
     * to the Mention button. */
    backToField: () => {
      requestAnimationFrame(() => {
        requestAnimationFrame(() => field.current?.focus());
      });
    },
    disabledKeys: full ? all : all.filter((id) => taken.has(id)),
    footer: footerOf(chips.length, crId),
    add: (item: PickerItem<Chip["kind"]>) => {
      if (full || taken.has(item.id)) return;
      setChips([...chips, { id: item.id, name: item.name, kind: item.kind }]);
      setSaid(`Mentioned ${item.name}.`);
      dropAt();
    },
    /** The chip is gone: focus goes back to the text field. */
    remove: (id: string) => {
      setChips(chips.filter((c) => c.id !== id));
      setSaid("Mention removed.");
      field.current?.focus();
    },
    clear: () => {
      setChips([]);
      setOpen(false);
    },
    /** What a reply sends: each chip as a department or a person. */
    body: () =>
      chips.map((c) => (c.kind === "department" ? { department_id: c.id } : { person_id: c.id })),
    routes: (): Routes => ({
      auto_route_departments: chips.filter((c) => c.kind === "department").map((c) => c.id),
      auto_route_people: chips.filter((c) => c.kind === "person").map((c) => c.id),
    }),
  };
}
