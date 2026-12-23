"use client";

// The copy button of DESIGN.md's Full Text Rule: an icon-only button beside a truncated path that
// copies the full text and announces "Copied" (or why it couldn't) in a polite status.
import { useState } from "react";
import { IconButton } from "./button";
import { Check, Copy } from "./icons";

export function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState<boolean | null>(null);
  return (
    <span className="inline-flex items-center">
      <IconButton
        label={label}
        icon={copied ? Check : Copy}
        onPress={() => {
          const clipboard = navigator.clipboard as Clipboard | undefined; // undefined over plain http
          const written = clipboard?.writeText(text) ?? Promise.reject(new Error("no clipboard"));
          written.then(
            () => {
              setCopied(true);
            },
            () => {
              setCopied(false);
            },
          );
        }}
      />
      <span role="status" className="sr-only">
        {copied === true && "Copied"}
        {copied === false && "Couldn't copy; select the text instead"}
      </span>
    </span>
  );
}
