"use client";

// The code path view: one table per system, in the API's order, divided by hairlines.
import type { ReactNode } from "react";
import { FlowCodePath } from "@/ui/flow-code-path";
import type { Half } from "@/ui/flow-rule";
import type { Role } from "@/ui/role-chip";
import type { SystemPath } from "../schemas";

export function FlowPaths({
  paths,
  roles,
  outlined,
  draftAction,
  onRuleStep,
}: {
  paths: SystemPath[];
  roles: Map<string, Role[]>;
  outlined: string | null | undefined;
  draftAction: (systemId: string) => ReactNode;
  onRuleStep: (systemId: string, half: Half, n: number) => void;
}) {
  return (
    <div className="divide-hairline grid divide-y">
      {paths.map((p) => (
        <FlowCodePath
          key={p.system_id}
          path={p}
          roles={roles.get(p.system_id) ?? []}
          outlined={outlined === p.system_id}
          draftAction={draftAction(p.system_id)}
          onRuleStep={(half, n) => {
            onRuleStep(p.system_id, half, n);
          }}
        />
      ))}
    </div>
  );
}
