"use client";

// What every part of the Contract page reads (PRD 12 §6: a feature-scoped context, not props passed
// down three levels): the contract, the simulation it pins, the CR, the people, the URL's state, the
// card to focus after a link to it (links navigate; see ContractLink), and signing.
import { createContext, useContext, useEffect } from "react";
import type { Cr } from "@/features/requests/schemas";
import type { Person } from "@/features/profile/api";
import type { Signing } from "./useSign";
import type { Contract, CrSimulation } from "./schemas";

export interface ContractView {
  id: string;
  contract: Contract;
  /** The pinned simulation's runs and scenarios; undefined while it loads, or when it's gone. */
  sim: CrSimulation | undefined;
  simPending: boolean;
  /** The API answered 404 for the pinned simulation. */
  simMissing: boolean;
  /** Why the pinned simulation didn't load, other than a 404; and reading it again. */
  simError: unknown;
  simRetry: () => void;
  cr: Cr | undefined;
  people: Person[];
  params: URLSearchParams;
  /** Focus this card once it's shown, after a link to it. */
  focusOn: (id: string) => void;
  /** Change the URL's state on this tab, in place (the open cell, the flow's view and trace). */
  setParams: (patch: Record<string, string | null>) => void;
  /** The card to focus once shown, and the system whose code path to outline in the flow. */
  focus: string | null;
  clearFocus: () => void;
  outlined: string | null;
  outline: (system: string | null) => void;
  /** Held here, so a tab switch inside the Undo window doesn't drop the signature. */
  signing: Signing;
}

export const ContractContext = createContext<ContractView | null>(null);

export function useContractView(): ContractView {
  const view = useContext(ContractContext);
  if (!view) throw new Error("useContractView needs ContractContext");
  return view;
}

/** Focus this card when a link elsewhere asked for it ("See them", "In the flow"). */
export function useFocusTarget(id: string) {
  const { focus, clearFocus } = useContractView();
  useEffect(() => {
    if (focus !== id) return;
    document.getElementById(id)?.focus();
    clearFocus();
  }, [focus, id, clearFocus]);
}
