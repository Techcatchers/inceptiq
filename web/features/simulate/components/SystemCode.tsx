"use client";

// A system's change, opened under its row: the change the run drafted, as a
// git-style diff (SystemChange), then View sandbox code (SandboxCode), for everyone. A link may open
// it on a run (&run=2), read once on open; the run picked carries between the change and the sandbox
// code, on the page, not in the URL. An old &fn=today is ignored.
import { useState } from "react";
import { useSimulateView } from "../context";
import { codeRuns } from "../helpers";
import type { System } from "../schemas";
import { useUrlState } from "../useUrlState";
import { SandboxCode } from "./SandboxCode";
import { SystemChange } from "./SystemChange";

export function SystemCode({ system }: { system: System }) {
  const { sim } = useSimulateView();
  const url = useUrlState();
  const runs = codeRuns(sim, system.id);
  // &run=2 is run 2, else the run that sets the figures; looked up by the run's index, since a run
  // with no code for this system isn't in the list.
  const [at, setAt] = useState(() => {
    const asked = Number(url.params.get("run") ?? "") - 1;
    const wanted = asked >= 0 ? asked : (sim.canonical ?? 0);
    return Math.max(
      runs.findIndex((r) => r.index === wanted),
      0,
    );
  });
  return (
    <>
      <SystemChange system={system} runs={runs} at={at} onPick={setAt} />
      <SandboxCode system={system} runs={runs} at={at} onPick={setAt} />
    </>
  );
}
