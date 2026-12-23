"use client";

// Signing (ADR 0012 §8.3, ADR 0014 §4), held in the browser for 10 seconds so it can be undone, then
// sent pinned to the version and fingerprint the signer saw, with the departments they chose from
// `can_sign` (a tagged signer's press counts for them as a person too). Navigating away inside the
// window sends it at once; closing or reloading the tab asks first (beforeunload). On success the
// contract is replaced with the API's; on a refusal (409: the version moved; 403: someone signed for
// that department first, or it isn't theirs) the contract and the CR are read again.
import { useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api/client";
import { useMutation, useQueryClient } from "@/lib/query";
import { signContract } from "./api";
import { contractKey } from "./hooks";
import type { Contract, SignAs } from "./schemas";

export const UNDO_MS = 10_000;

/** The contract as the signer saw it, and what they chose to sign as. */
interface Held {
  contract: Contract;
  as: SignAs;
}

export interface Signing {
  /** What's being signed, during the Undo window or while it sends. */
  held: SignAs | null;
  sending: boolean;
  /** What the last signature did: signed, the version moved under it, refused (403), or another
   * error. */
  outcome:
    | { kind: "signed"; version: number; as: SignAs }
    | { kind: "moved"; version: number }
    | { kind: "refused"; version: number; as: SignAs }
    | { kind: "error"; error: unknown }
    | null;
  /** Sign as these: some or all of `can_sign`'s departments, and the person when tagged. */
  sign: (as: SignAs) => void;
  undo: () => void;
}

const bodyOf = ({ contract: c, as }: Held) => ({
  version: c.version,
  fingerprint: c.fingerprint,
  departments: as.departments.map((d) => d.id),
});

/** Read the contract and the CR again, after a refusal. */
const refresh = (client: ReturnType<typeof useQueryClient>, crId: string) =>
  Promise.all([
    client.invalidateQueries({ queryKey: contractKey(crId) }),
    client.invalidateQueries({ queryKey: ["cr", crId] }),
  ]);

/** Ask before closing or reloading the tab while a signature waits in the browser. */
function useLeaveGuard(active: boolean) {
  useEffect(() => {
    if (!active) return;
    const guard = (event: BeforeUnloadEvent) => {
      event.preventDefault();
    };
    window.addEventListener("beforeunload", guard);
    return () => {
      window.removeEventListener("beforeunload", guard);
    };
  }, [active]);
}

export function useSign(contract: Contract | undefined, onSigned: () => void): Signing {
  const client = useQueryClient();
  const [held, setHeld] = useState<SignAs | null>(null);
  const [outcome, setOutcome] = useState<Signing["outcome"]>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const pending = useRef<Held | null>(null);
  const send = useMutation({
    mutationFn: (h: Held) => signContract(h.contract.cr_id, bodyOf(h)),
    onSuccess: (next, h) => {
      client.setQueryData(contractKey(next.cr_id), next);
      void client.invalidateQueries({ queryKey: ["cr", next.cr_id] });
      setOutcome({ kind: "signed", version: h.contract.version, as: h.as });
      onSigned();
    },
    onError: (error, h) => {
      void refresh(client, h.contract.cr_id);
      const status = error instanceof ApiError ? error.status : null;
      const version = h.contract.version;
      setOutcome(
        status === 409
          ? { kind: "moved", version }
          : status === 403
            ? { kind: "refused", version, as: h.as }
            : { kind: "error", error },
      );
    },
    onSettled: () => {
      setHeld(null);
    },
  });
  useLeaveGuard(held !== null && !send.isPending);
  // Leaving the page inside the window (in-app navigation) sends what was held, at once.
  useEffect(
    () => () => {
      clearTimeout(timer.current);
      const left = pending.current;
      pending.current = null;
      if (left)
        void signContract(left.contract.cr_id, bodyOf(left)).then(
          (next) => client.setQueryData(contractKey(next.cr_id), next),
          () => refresh(client, left.contract.cr_id),
        );
    },
    [client],
  );
  return {
    held,
    sending: send.isPending,
    outcome,
    sign: (as) => {
      if (!contract?.can_sign) return;
      clearTimeout(timer.current);
      const next: Held = { contract, as };
      pending.current = next;
      setOutcome(null);
      setHeld(as);
      timer.current = setTimeout(() => {
        pending.current = null;
        send.mutate(next);
      }, UNDO_MS);
    },
    undo: () => {
      clearTimeout(timer.current);
      pending.current = null;
      setHeld(null);
    },
  };
}
