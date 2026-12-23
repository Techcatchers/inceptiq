"use client";

// How the change flows, on Simulate and the Contract page:
// `ui/flow-card` with this simulation's views. The view is in the URL (&flow=code; absent is The
// rule). The rule's steps carry their decision and assumed tags (StepTags); a code path row's
// rule-step link switches to The rule and focuses that step; Trace one scenario goes under both.
import type { ReactNode } from "react";
import { FlowCard } from "@/ui/flow-card";
import { FlowRule, ruleStepId, type RuleSystem } from "@/ui/flow-rule";
import type { Role } from "@/ui/role-chip";
import { codeLede, ruleLede, viewOf } from "../flow-view";
import type { FlowTrace, SystemPath } from "../schemas";
import { FlowPaths } from "./FlowPaths";
import { FlowTraceBlock } from "./FlowTraceBlock";
import { StepTags, type StepTagContext } from "./StepTags";

type Url = { params: URLSearchParams; set: (patch: Record<string, string | null>) => void };

export interface ChangeFlowProps {
  /** The card's id, when a link elsewhere focuses it (the contract's "In the flow"). */
  id?: string;
  rule: RuleSystem[];
  paths: SystemPath[];
  trace: FlowTrace[];
  roles: Map<string, Role[]>;
  scenarios: { id: string; title: string; exercises?: string[] }[];
  tags: StepTagContext;
  /** "run 1": the picked run. */
  run: string;
  url: Url;
  /** View the draft, after a system's Where the draft lands. */
  draftAction: (systemId: string) => ReactNode;
  /** The system a link elsewhere pointed at: its code path is outlined. */
  outlined?: string | null;
  /** In a section that names it: no card title. */
  untitled?: boolean;
}

/** Every system's label, by id, for the trace. */
const labelsOf = (rule: RuleSystem[], paths: SystemPath[]) =>
  new Map([
    ...rule.map((s) => [s.id, s.label] as const),
    ...paths.map((p) => [p.system_id, p.label] as const),
  ]);

export function ChangeFlowCard(props: ChangeFlowProps) {
  const { id, rule, paths, trace, roles, scenarios, tags, run, url, draftAction, outlined } = props;
  const { untitled } = props;
  const hasCode = paths.length > 0;
  const view = hasCode ? viewOf(url.params.get("flow")) : "rule";
  return (
    <FlowCard
      id={id}
      untitled={untitled}
      view={view}
      onView={(next) => {
        url.set({ flow: next === "code" ? "code" : null });
      }}
      hasCode={hasCode}
      empty={!hasCode && rule.every((s) => s.today.length === 0 && s.after.length === 0)}
      lede={view === "code" ? codeLede(run, paths) : ruleLede(run, rule)}
      rule={() => (
        <FlowRule systems={rule} tags={(line) => <StepTags line={line} context={tags} />} />
      )}
      code={(toRule) => (
        <FlowPaths
          paths={paths}
          roles={roles}
          outlined={outlined}
          draftAction={draftAction}
          onRuleStep={(system, half, n) => {
            toRule(ruleStepId(system, half, n));
          }}
        />
      )}
      after={
        trace.length > 0 && (
          <FlowTraceBlock
            trace={trace}
            scenarios={scenarios}
            systems={labelsOf(rule, paths)}
            run={run}
            url={url}
          />
        )
      }
    />
  );
}
