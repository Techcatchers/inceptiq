"use client";

// Requests' search (DESIGN.md, Requests: Search): a 2.25rem field with the Search icon at its start,
// named "Search requests", and a clear button once it holds text. It searches the server across all
// four lists after a 300 ms pause (the caller's useSearchText). / focuses it from anywhere outside a
// field; Esc in it clears it.
import { useEffect, useRef } from "react";
import { IconButton } from "@/ui/button";
import { Search, X } from "@/ui/icons";
import { Input, Label, TextField } from "@/ui/text-field";

/** Is the key press inside something that takes text? */
const typing = (t: EventTarget | null) =>
  t instanceof HTMLElement &&
  (t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName));

export function RequestSearch({
  text,
  setText,
  onClear,
}: {
  text: string;
  setText: (text: string) => void;
  /** Clear it now, without the pause. */
  onClear: () => void;
}) {
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey || typing(e.target)) return;
      e.preventDefault();
      field.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, []);
  const clear = () => {
    onClear();
    field.current?.focus();
  };
  return (
    <TextField
      value={text}
      // A NUL is the API's 422: a pasted one never reaches the search.
      onChange={(t) => {
        setText(t.replaceAll("\0", ""));
      }}
      className="relative min-w-0 flex-[1_1_22rem] max-sm:basis-full sm:max-w-120"
    >
      <Label className="sr-only">Search requests</Label>
      <Search
        aria-hidden="true"
        className="text-ink-subtle pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2"
      />
      <Input
        ref={field}
        type="search"
        name="q"
        autoComplete="off"
        spellCheck={false}
        aria-keyshortcuts="/"
        placeholder="Search by title, CR ID, Jira key or words"
        onKeyDown={(e) => {
          if (e.key === "Escape" && text) {
            e.preventDefault();
            clear();
          }
        }}
        className="w-full pr-9 pl-9 [&::-webkit-search-cancel-button]:hidden"
      />
      {text && (
        <span className="absolute top-1/2 right-1.5 -translate-y-1/2">
          <IconButton label="Clear search" icon={X} onPress={clear} />
        </span>
      )}
    </TextField>
  );
}
