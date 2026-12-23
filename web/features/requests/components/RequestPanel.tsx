"use client";

// The request in full, in its owner's words (ADR 0008 §6), in the header band so it's on every tab:
// clamped to 3 lines, with Show all only when the text is actually clamped (measured, and again when
// the band resizes). Screen readers always get the whole text. After an edit, who edited it (the owner
// or an admin) and when; once approvals were requested, the read-only reason (`lock`).
import { useEffect, useRef, useState } from "react";
import { formatTime } from "@/lib/dates";
import { TextButton } from "@/ui/button";
import { cn } from "@/ui/cn";
import type { Cr } from "../schemas";
import { LockLine } from "./LockLine";

const TEXT_ID = "cr-request-text";

export function RequestPanel({ cr, lock }: { cr: Cr; lock: boolean }) {
  const text = useRef<HTMLQuoteElement>(null);
  const [open, setOpen] = useState(false);
  const [clamped, setClamped] = useState(false);
  useEffect(() => {
    const el = text.current;
    if (!el || open) return;
    const fit = () => {
      setClamped(el.scrollHeight > el.clientHeight + 1);
    };
    const observer = new ResizeObserver(fit);
    observer.observe(el);
    return () => {
      observer.disconnect();
    };
  }, [open, cr.text]);
  const edited = cr.run.edited;
  const locked = lock ? cr.run.edit_locked_at : null;
  return (
    <figure aria-label="The request" className="bg-surface grid gap-1 rounded-md px-4 py-3">
      <blockquote
        ref={text}
        id={TEXT_ID}
        className={cn(
          "max-w-[72ch] [overflow-wrap:anywhere] whitespace-pre-line",
          !open && "line-clamp-3",
        )}
      >
        {cr.text}
      </blockquote>
      {(open || clamped) && (
        <TextButton
          aria-expanded={open}
          aria-controls={TEXT_ID}
          onPress={() => {
            setOpen(!open);
          }}
        >
          {open ? "Show less" : "Show all"}
        </TextButton>
      )}
      {(edited || locked) && (
        <figcaption className="text-meta text-ink-muted grid gap-1">
          {edited && (
            <span>
              Edited by {edited.by.display_name} ·{" "}
              <time dateTime={edited.at} className="tabular-nums">
                {formatTime(edited.at)}
              </time>{" "}
              · the earlier text is in Conversation
            </span>
          )}
          {locked && <LockLine at={locked} />}
        </figcaption>
      )}
    </figure>
  );
}
