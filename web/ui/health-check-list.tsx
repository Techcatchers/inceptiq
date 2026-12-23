// A list of checks, each with a state (icon and label), what was found, and when (approved Connect
// GitHub step 4). Below 40rem the detail and the time wrap under the title.
import type { ReactNode } from "react";
import { StatusLabel, type StatusTone } from "./status-label";

export interface HealthCheck {
  id: string;
  title: ReactNode;
  tone: StatusTone;
  /** What the icon means, for screen readers: "Passed", "Failed", "Running". */
  status: string;
  detail: ReactNode;
  at?: ReactNode;
}

export function HealthCheckList({ label, checks }: { label: string; checks: HealthCheck[] }) {
  return (
    <ol aria-label={label} className="border-hairline border-y">
      {checks.map((check) => (
        <li
          key={check.id}
          className="border-hairline grid grid-cols-[1.25rem_minmax(0,1fr)] items-start gap-x-3 gap-y-1 px-4 py-3 not-first:border-t sm:grid-cols-[1.25rem_11rem_minmax(0,1fr)_auto]"
        >
          <StatusLabel tone={check.tone} className="mt-0.5">
            <span className="sr-only">{check.status}</span>
          </StatusLabel>
          <span className="font-medium">{check.title}</span>
          <span className="text-ink-muted col-start-2 min-w-0 sm:col-start-auto">
            {check.detail}
          </span>
          {check.at && (
            <span className="text-meta text-ink-subtle col-start-2 whitespace-nowrap sm:col-start-auto">
              {check.at}
            </span>
          )}
        </li>
      ))}
    </ol>
  );
}
