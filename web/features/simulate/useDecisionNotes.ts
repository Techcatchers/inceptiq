"use client";

// The decisions a rule step rests on, on Simulate, for its decision tags' popovers: each label's
// question as LOGIQ asked it and the decision in force, who answered and when, from the CR's
// conversation. A later entry's question with the same label replaces an earlier one's, decided or
// not, so a question asked again shows no stale answer. Until it loads, or for a label it doesn't
// hold, a tag shows without its popover. The Contract page reads its version's own decisions instead.
import { useMemo } from "react";
import { useConversation } from "@/features/requests/hooks";

export interface DecisionData {
  question: string;
  answer: string;
  by: string | null;
  at: string;
}

export function useDecisionNotes(crId: string): Map<string, DecisionData> {
  const { data } = useConversation(crId);
  return useMemo(() => {
    const notes = new Map<string, DecisionData>();
    for (const q of (data ?? []).flatMap((e) => e.questions)) {
      if (!q.decision) {
        notes.delete(q.label);
        continue;
      }
      notes.set(q.label, {
        question: q.text,
        answer: q.decision.value,
        by: q.decision.by?.display_name ?? null,
        at: q.decision.at,
      });
    }
    return notes;
  }, [data]);
}
