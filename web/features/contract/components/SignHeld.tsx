"use client";

// The Sign card's footer while a signature is held: "Signing v1 in 10 s", focused as it appears so a
// keyboard or screen-reader user hears it, with Undo until it sends.
import { useEffect, useRef } from "react";
import { Button } from "@/ui/button";
import { UNDO_MS } from "../useSign";

export function SignHeld({
  v,
  sending,
  onUndo,
}: {
  v: string;
  sending: boolean;
  onUndo: () => void;
}) {
  const result = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    result.current?.focus();
  }, []);
  return (
    <>
      <p ref={result} tabIndex={-1} role="status" className="font-medium outline-none">
        {sending ? `Signing ${v}…` : `Signing ${v} in ${String(UNDO_MS / 1000)} s`}
      </p>
      {!sending && (
        <Button variant="secondary" onPress={onUndo}>
          Undo
        </Button>
      )}
    </>
  );
}
