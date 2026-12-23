"use client";

// The exploration card:
// one health-check row per repo, then the Linker's row, then LOGIQ's read as the last row, so
// the stage reads as one ordered list (sync, link, read). Times are relative, exact on hover; a row's
// shows only when it differs from the header's.
// It's the focus card only when the stage failed, where Retry is the view's one primary. Explore again
// and Retry both call retry_cr; the button stays pending until a poll shows the stage moving.
import type { ReactNode } from "react";
import { useManifests } from "@/features/integrations/hooks";
import { formatRelative, isTime } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { HealthCheckList, type HealthCheck } from "@/ui/health-check-list";
import { StatusLabel } from "@/ui/status-label";
import { actionOf, repoName, stageOf, unreadable } from "../impact";
import type { Impact } from "../impact-schemas";
import { ExploreAgain } from "./ExploreAgain";
import { InkWords } from "./InkWords";
import { explorationCopy, explored, linkRow, logiqAt, systemRow } from "../exploration-copy";
import type { PlanSystem } from "../impact-plan-schemas";
import { When } from "./When";

const rowTitle = (name: ReactNode, sub: string) => (
  <span className="grid min-w-0">
    {name}
    <span className="text-meta text-ink-muted font-normal">{sub}</span>
  </span>
);

const atVersion = (v: string | null) =>
  v && isTime(v) ? (
    <>
      {" "}
      at its version from <When at={v} />
    </>
  ) : null;

/** A planning model's row (ADR 0016 §7): read at its version, synced since, or gone from the graph. */
function modelRow(m: PlanSystem): Pick<HealthCheck, "tone" | "status" | "detail"> {
  if (m.state === "removed")
    return {
      tone: "warn",
      status: "Removed",
      detail: "Removed: the model no longer holds the line items LOGIQ chose",
    };
  if (m.state === "stale")
    return {
      tone: "warn",
      status: "Stale",
      detail: <>Stale: explored{atVersion(m.version)}, and synced since</>,
    };
  return { tone: "ok", status: "Explored", detail: <>Explored{atVersion(m.version)}</> };
}

/** The steps: each repo's sync, the Linker, then LOGIQ's read. A row's time shows only when it
 * differs from the header's. */
function steps(
  impact: Impact,
  copy: ReturnType<typeof explorationCopy>,
  nameOf: (plugin: string) => string | null,
): HealthCheck[] {
  const header = copy.label.at ? impact.at : null;
  const at = (iso: string | null | undefined) =>
    iso && (!header || formatRelative(iso) !== formatRelative(header)) ? (
      <When at={iso} />
    ) : undefined;
  const link = linkRow(impact);
  return [
    ...impact.systems.map((s) => ({
      ...systemRow(s, impact),
      at: at(s.synced_at),
      title: rowTitle(
        <code translate="no" className="font-mono break-all">
          {s.object}
        </code>,
        nameOf(s.system) ?? "Code connection",
      ),
    })),
    ...impact.planning.map((m) => ({
      id: m.object,
      ...modelRow(m),
      title: rowTitle(
        <span translate="no" className="wrap-break-word">
          {m.label}
        </span>,
        (m.system && nameOf(m.system)) ?? "Planning connection",
      ),
    })),
    ...(link
      ? [
          {
            id: "link",
            title: rowTitle("LOGIQ", `links your words to ${explored(impact).noun}`),
            tone: link.tone,
            status: link.status,
            detail: (
              <>
                {link.lead}
                {link.terms.length > 0 && <InkWords words={link.terms} />}
              </>
            ),
            at: at(impact.link?.at),
          },
        ]
      : []),
    {
      id: "logiq",
      title: rowTitle("LOGIQ", `reads the ${explored(impact).things}`),
      ...copy.logiq,
      at: at(logiqAt(impact, copy.logiq)),
    },
  ];
}

export function ExplorationCard({
  impact,
  crId,
  errorKind,
  retry,
}: {
  impact: Impact;
  crId: string;
  /** Why the explore run failed, from the CR's `run`. */
  errorKind: string | null;
  retry: { onPress: () => void; pending: boolean; error: string | null };
}) {
  const manifests = useManifests().data;
  /** A plugin's name from its manifest: `system` is the plugin's ID. */
  const nameOf = (plugin: string) => manifests?.find((m) => m.id === plugin)?.name ?? null;
  const view = stageOf(impact);
  const action = actionOf(impact);
  const missing = unreadable(impact);
  const blocked = missing.find((s) => s.state === "blocked_on_access");
  const copy = explorationCopy(impact, {
    crId,
    errorKind,
    missing: missing.map((s) => repoName(s.object)),
  });
  const header = copy.label.at ? impact.at : null;
  return (
    <Card variant={view === "failed" ? "focus" : "default"}>
      <CardHeader>
        <AgentMark agent="LOGIQ" size="sm" />
        <CardTitle>{copy.title}</CardTitle>
        <span aria-live="polite" className="text-meta ml-auto tabular-nums">
          <StatusLabel tone={copy.label.tone}>
            {copy.label.text}
            {header && (
              <>
                {" · "}
                <When at={header} />
              </>
            )}
          </StatusLabel>
        </span>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">{copy.body}</p>
        {retry.error && (
          <p role="alert" className="text-danger">
            It didn&apos;t start: {retry.error}
          </p>
        )}
      </CardBody>
      <HealthCheckList label="Exploration, step by step" checks={steps(impact, copy, nameOf)} />
      {action && (
        <ExploreAgain
          action={action}
          blocked={
            blocked ? { connectionId: blocked.connection_id, name: nameOf(blocked.system) } : null
          }
          pending={retry.pending}
          onPress={retry.onPress}
        />
      )}
    </Card>
  );
}
