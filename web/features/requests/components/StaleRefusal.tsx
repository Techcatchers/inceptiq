"use client";

// Approve's 409 for a stale snapshot (ADR 0015 §3): the server's
// words inline under the approve card's footer, as an alert. Approve turns disabled once the CR is read
// again, so focus moves here, never lost to the page. Any other refusal is the card's banner.
import { useEffect, useRef } from "react";
import { CircleX } from "@/ui/icons";
import { isStaleRefusal } from "../approve-generic";

export function StaleRefusal({ error }: { error: Error | null }) {
  const ref = useRef<HTMLParagraphElement>(null);
  const stale = isStaleRefusal(error);
  useEffect(() => {
    if (stale) ref.current?.focus();
  }, [stale]);
  if (!isStaleRefusal(error)) return null;
  return (
    <p
      ref={ref}
      role="alert"
      tabIndex={-1}
      className="text-meta text-danger flex basis-full items-start gap-1.5 outline-none"
    >
      <CircleX aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
      {error.message}.
    </p>
  );
}
