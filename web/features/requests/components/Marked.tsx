// A search's hits in a request row (DESIGN.md, Request row: search hits): each word of the search in
// `text` wrapped in <mark>, on the accent tint with a 1px accent ring, never the tint alone. The words
// are matched as the API matches them, case-insensitively; marking never cuts the text.
import type { ReactNode } from "react";

const MARK = "bg-accent-tint ring-accent rounded-xs text-inherit ring-1";

/** The search's words, lowercased. */
export const termsOf = (q: string) => q.trim().toLowerCase().split(/\s+/).filter(Boolean);

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

export function Marked({ text, terms }: { text: string; terms: string[] }) {
  if (terms.length === 0) return text;
  const parts = text.split(new RegExp(`(${terms.map(escape).join("|")})`, "gi"));
  return parts.map((p, i): ReactNode =>
    i % 2 === 1 ? (
      <mark key={i} className={MARK}>
        {p}
      </mark>
    ) : (
      p
    ),
  );
}

/** A CR ID hit: a word of digits ("1048", "CR-1048", "cr1048") that starts its number. */
export const idHit = (id: string, terms: string[]) =>
  terms.some((t) => {
    const digits = t.replace(/^cr-?/, "");
    return /^\d+$/.test(digits) && id.replace(/^CR-/, "").startsWith(digits);
  });

/** All of `text` marked, or none. */
export const Whole = ({ text, hit }: { text: string; hit: boolean }) =>
  hit ? <mark className={MARK}>{text}</mark> : text;
