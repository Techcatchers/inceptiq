"use client";

// Retire and Supersede's form: the reason (1–500 characters, required), the replacement (Supersede
// only), and the commit. A missing reason or choice is refused before anything is sent, with the focus
// on the field; the API's own refusal (409, 422) comes back as `retire.error`.
import { useState, type RefObject } from "react";
import { useRetireDecision } from "./hooks";

const MAX = 500;

export function useRetireForm(
  id: string,
  {
    supersede,
    onDone,
    field,
    choices,
  }: {
    supersede: boolean;
    onDone: (text: string) => void;
    /** The reason's field, focused when it's refused. */
    field: RefObject<HTMLTextAreaElement | null>;
    /** Supersede's options, whose first radio takes the focus when none is chosen. */
    choices: RefObject<HTMLDivElement | null>;
  },
) {
  const retire = useRetireDecision(id);
  const [reason, setReason] = useState("");
  const [choice, setChoice] = useState<string | null>(null);
  const [error, setError] = useState<{ reason?: string; choice?: string } | null>(null);
  const commit = () => {
    const trimmed = reason.trim();
    if (supersede && !choice) {
      setError({ choice: "Choose the decision that replaces it." });
      choices.current?.querySelector<HTMLInputElement>("input[type=radio]")?.focus();
      return;
    }
    if (!trimmed || trimmed.length > MAX) {
      setError({
        reason: trimmed ? `At most ${String(MAX)} characters.` : "Say why, in a few words.",
      });
      field.current?.focus();
      return;
    }
    setError(null);
    const by = supersede ? choice : null;
    retire.mutate(by ? { reason: trimmed, superseded_by: by } : { reason: trimmed }, {
      onSuccess: () => {
        onDone(by ? `${id} superseded by ${by}` : `${id} retired`);
      },
    });
  };
  const choose = (next: string) => {
    setChoice(next);
    setError(null);
  };
  const verb = supersede ? "Supersede" : "Retire";
  return {
    retire,
    reason,
    setReason,
    choice,
    choose,
    error,
    commit,
    verb,
    /** The commit: "Retire D-0142", "Supersede with D-0184", "Retiring…" while it runs. */
    label: retire.isPending
      ? `${supersede ? "Superseding" : "Retiring"}…`
      : supersede && choice
        ? `Supersede with ${choice}`
        : `${verb} ${id}`,
  };
}
