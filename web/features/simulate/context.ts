"use client";

// What every part of the generic Simulate tab reads (PRD 12 §6: a feature-scoped context, not props
// passed down three levels): the CR, the simulation shown, who may act, the polite announcer, Try
// your own's open form, and where focus goes after Keep or Remove.
import type { ReactNode } from "react";
import { createContext, useContext } from "react";
import type { Cr } from "@/features/requests/schemas";
import type { CrSimulation, Scenario, SimRecord, TryOut } from "./schemas";

/** The approve card's slot (features/requests' card), rendered last in every state: the simulation
 * on screen (the last ok one when the current run failed or runs again, else the current one, which
 * may be `running` or `no_logic`), and whether it's stale or a new run is under way. Approve waits
 * unless `sim.state` is ok and neither flag is set. */
export type ApproveSlot = (state: {
  sim: CrSimulation;
  stale: boolean;
  running: boolean;
  /** In a two-run row's Approve section, whose heading names it: no card title of its own. */
  untitled?: boolean;
}) => ReactNode;

/** A record a person tried: its label (Y1, Y2, never reused on this page), title and kind, its cells
 * across every run, and the simulation they ran on. */
export interface Tried {
  n: string;
  simulationId: string;
  title: string;
  kind: Scenario["kind"];
  record: SimRecord;
  cells: TryOut["cells"];
}

export interface TryCopy {
  id: string;
  record: SimRecord;
}
export interface TryForm {
  key: number;
  copy: TryCopy | null;
}

export interface SimulateView {
  id: string;
  cr: Cr;
  /** The simulation whose results show: the current one, or the last ok one when it failed. */
  sim: CrSimulation;
  /** The current run failed: the results are the last ok run's, chipped "Stale · <time>". */
  stale: boolean;
  /** PROTOLAB is running again: the results stay until it finishes; Re-run, Try and Keep wait. */
  running: boolean;
  /** The API says the caller may run PROTOLAB again (`can_rerun`: the owner or an admin). */
  steer: boolean;
  /** An editor or admin: Keep and Remove. */
  edit: boolean;
  /** Say something politely (the tab's one live region). */
  say: (message: string) => void;
  /** Try your own's form when open: empty, or a copy of a scenario's record. `key` resets it. */
  tryForm: TryForm | null;
  /** Open Try your own, empty or with a copy of a scenario's record; null closes it. */
  openTry: (copy: TryCopy | null) => void;
  closeTry: () => void;
  /** After Keep or Remove: the drafting card takes focus once it shows. */
  focusDrafting: () => void;
}

export const SimulateContext = createContext<SimulateView | null>(null);

export function useSimulateView(): SimulateView {
  const view = useContext(SimulateContext);
  if (!view) throw new Error("useSimulateView needs SimulateContext");
  return view;
}
