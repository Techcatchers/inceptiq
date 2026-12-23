"use client";

// A suggestion row's line under its text: the change-type tag, "Touches", two cited entries, then
// "+N more", which shows the rest inline ("Show fewer" hides them). On phones it's two fixed lines that
// truncate: the tag, "Touches" and the first entry, then the second entry and "+N more".
import { useId, useState } from "react";
import { TextButton } from "@/ui/button";
import { Code, FileText, Layers } from "@/ui/icons";
import { splitPath } from "../helpers";
import type { Touch } from "../suggest-schemas";
import { touchKind, touchText } from "../suggest-helpers";

const SHOWN = 2;
const ICON = { planning: Layers, file: FileText, function: Code };
/** On phones, a group is one row that truncates; on wider screens it flows inline. */
const PHONE_LINE = "contents max-sm:flex max-sm:min-w-0 max-sm:items-center max-sm:gap-2";

// A planning entry is "model · line item"; a file the repo, then the path in mono, cut directory
// first; a function the file, then the name in mono. The full text is in the title.
function entry(t: Touch, key: number) {
  const kind = touchKind(t.kind);
  const Icon = ICON[kind];
  const { dir, base } = splitPath(t.label);
  return (
    <span
      key={key}
      title={touchText(t)}
      className="text-ink-muted inline-flex max-w-full min-w-0 items-center gap-1 whitespace-nowrap"
    >
      <Icon aria-hidden="true" className="text-ink-subtle size-3 shrink-0" />
      {kind === "file" ? (
        <span translate="no" className="flex min-w-0 overflow-hidden">
          {t.parent && <span className="shrink-0">{t.parent} ·&nbsp;</span>}
          <span className="min-w-6 truncate font-mono">{dir}</span>
          <span className="shrink-0 font-mono">{base}</span>
        </span>
      ) : (
        <span className="min-w-0 truncate">
          {t.parent && `${t.parent} · `}
          {kind === "function" ? (
            <span translate="no" className="font-mono">
              {t.label}
            </span>
          ) : (
            t.label
          )}
        </span>
      )}
    </span>
  );
}

export function TouchesLine({ tag, touches }: { tag: string; touches: Touch[] }) {
  const extraId = useId();
  const [open, setOpen] = useState(false);
  const [first, second] = touches.slice(0, SHOWN);
  const extra = touches.slice(SHOWN);
  return (
    <p className="text-meta text-ink-muted col-span-full flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 pr-2 max-sm:grid max-sm:gap-1 max-sm:pr-0">
      <span className={PHONE_LINE}>
        <span className="text-tag bg-surface-muted shrink-0 rounded-sm px-1.5 py-0.5 leading-tight font-medium">
          {tag}
        </span>
        {first && <span className="text-ink-subtle shrink-0">Touches</span>}
        {first && entry(first, 0)}
      </span>
      {(second !== undefined || extra.length > 0) && (
        <span className={PHONE_LINE}>
          {second && entry(second, 1)}
          {extra.length > 0 && (
            <TextButton
              // Underlined as a text link is (0.2em offset); -mx-1 px-1 widens the hit area, not the gap.
              aria-expanded={open}
              aria-controls={extraId}
              onPress={() => {
                setOpen(!open);
              }}
              className="relative z-1 -mx-1 min-h-6 shrink-0 px-1 font-normal underline decoration-1 underline-offset-[0.2em]"
            >
              <span className="text-meta">
                {open ? (
                  "Show fewer"
                ) : (
                  <>
                    +{extra.length} more <span className="sr-only">it touches</span>
                  </>
                )}
              </span>
            </TextButton>
          )}
        </span>
      )}
      {extra.length > 0 && (
        <span id={extraId} hidden={!open} className="contents max-sm:grid max-sm:gap-1">
          {extra.map((t, i) => entry(t, i + SHOWN))}
        </span>
      )}
    </p>
  );
}
