"use client";

// Trace one scenario under How the change flows, kept in the URL: open while &trace=<scenario> is
// present (&trace=s6 opens on S6), closed without it.
import { useId } from "react";
import { TraceScenario } from "@/ui/flow-trace";
import type { FlowTrace } from "../schemas";

export function FlowTraceBlock({
  trace,
  scenarios,
  systems,
  run,
  url,
}: {
  trace: FlowTrace[];
  scenarios: { id: string; title: string }[];
  /** Every system's label, by id. */
  systems: Map<string, string>;
  run: string;
  url: { params: URLSearchParams; set: (patch: Record<string, string | null>) => void };
}) {
  const id = useId();
  const traced = scenarios.filter((s) => trace.some((t) => t.scenario === s.id));
  const asked = url.params.get("trace");
  const chosen =
    traced.find((s) => s.id.toLowerCase() === asked?.toLowerCase())?.id ?? traced[0]?.id ?? "";
  const systemIds = [...new Set(trace.map((t) => t.system_id))];
  return (
    <TraceScenario
      id={id}
      open={asked !== null}
      onToggle={(open) => {
        url.set({ trace: open ? chosen : null });
      }}
      scenarios={traced.map((s) => ({ id: s.id, label: `${s.id} · ${s.title}` }))}
      value={chosen}
      onPick={(scenario) => {
        url.set({ trace: scenario });
      }}
      systems={systemIds.map((s) => ({ id: s, label: systems.get(s) ?? s }))}
      traces={trace.filter((t) => t.scenario === chosen)}
      source={`${run}'s trace`}
    />
  );
}
