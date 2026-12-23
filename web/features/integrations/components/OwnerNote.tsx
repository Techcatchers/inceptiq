"use client";

// "Copy a note for an owner" (approved OAuth delta, screen 2): when GitHub sends the install to an
// owner for approval, the admin can paste them a short explanation. "Copied" is announced.
import { useState } from "react";
import { Button } from "@/ui/button";
import { Check, Copy } from "@/ui/icons";

const NOTE =
  "GitHub sent you a request to approve the INCEPTIQ app. It asks for read-only access to code " +
  "and repository details, so INCEPTIQ can see what a change touches and who owns it. It never " +
  "writes to GitHub. Could you approve it?";

export function OwnerNote() {
  const [copied, setCopied] = useState<boolean | null>(null);
  return (
    <>
      <Button
        variant="secondary"
        onPress={() => {
          // No clipboard outside a secure context: say so, as for a refusal.
          const clipboard = navigator.clipboard as Clipboard | undefined; // undefined over plain http
          const written = clipboard?.writeText(NOTE) ?? Promise.reject(new Error("no clipboard"));
          written.then(
            () => {
              setCopied(true);
            },
            () => {
              setCopied(false);
            },
          );
        }}
      >
        {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
        Copy a note for an owner
      </Button>
      <span role="status" className="text-meta text-ink-muted">
        {copied === true && "Copied the note."}
        {copied === false && "Couldn't copy; select the text in your mail instead."}
      </span>
    </>
  );
}
