// "Make CRs from" on the scope step: the optional filter, under the
// projects after a hairline, saved with them by "Use N projects".
import type { ComponentProps } from "react";
import { IntakeFilter } from "./IntakeFilter";

const HINT =
  "A Jira filter (JQL), applied inside the projects above. A matching issue becomes a request when it's created or updated from now on: the backlog never does. Leave it empty and these projects are read for context only.";

const LABEL = (
  <span className="flex items-center gap-2">
    <span className="text-title font-semibold">Make CRs from</span>
    <span className="text-tag text-ink-muted bg-surface-muted rounded-sm px-1.5 py-0.5 font-medium">
      Optional
    </span>
  </span>
);

type Props = Omit<ComponentProps<typeof IntakeFilter>, "label" | "hint" | "placeholder">;

export function ScopeIntake(props: Props) {
  return (
    <div className="border-hairline border-t pt-4">
      <IntakeFilter
        {...props}
        label={LABEL}
        hint={HINT}
        placeholder="For example: labels = inceptiq AND statusCategory != Done"
      />
    </div>
  );
}
