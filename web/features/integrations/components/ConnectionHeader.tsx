"use client";

// The connection page's header (approved OAuth delta, screen 4): the plugin and its health, then
// "Connected as … · on … by … on <date> · used by everyone in …", where the sign-in reads in the
// plugin's word ("on kestrel-co", "tenant Kestrel Components"). Non-admins, who aren't
// sent the account, read "Connected by …", and a note naming the admin. A row connected by a pasted
// token (ADR 0019 §11) reads "Connected with a personal access token · Organization … · set by …, 2
// days ago", the exact time on hover.
import type { Ref } from "react";
import { formatDate } from "@/lib/dates";
import { useDocumentTitle } from "@/lib/title";
import { Lock } from "@/ui/icons";
import { PageHeader } from "@/ui/page";
import { StatusLabel } from "@/ui/status-label";
import type { Project } from "@/features/profile/api";
import { usePeople } from "@/features/profile/hooks";
import type { Connection } from "../api";
import { health, personName, placeOf, pluginName } from "../helpers";
import { isTokenRow } from "../token-helpers";
import { IntegrationsCrumbs } from "./IntegrationsCrumbs";
import { TokenLine } from "./TokenLine";

interface Props {
  connection: Connection;
  project: Project;
  isAdmin: boolean;
  admins: string | null;
  titleRef?: Ref<HTMLHeadingElement>;
}

export function ConnectionHeader({ connection: c, project, isAdmin, admins, titleRef }: Props) {
  const people = usePeople().data ?? [];
  const state = health(c);
  const place = placeOf(c);
  useDocumentTitle([project.name, "Integrations"]);
  return (
    <>
      <PageHeader
        titleRef={titleRef}
        crumbs={<IntegrationsCrumbs projectName={project.name} plugin={c.plugin_id} />}
        project={project}
        title={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {pluginName(c.plugin_id)}{" "}
            <StatusLabel tone={state.tone} className="text-body font-normal">
              {state.label}
            </StatusLabel>
          </span>
        }
        meta={
          isTokenRow(c) ? (
            <TokenLine connection={c} project={project} />
          ) : (
            <>
              {c.account ? (
                <>
                  Connected as <strong className="text-ink font-semibold">{c.account}</strong>
                  {place && ` · ${place}`} by{" "}
                </>
              ) : (
                "Connected by "
              )}
              {personName(people, c.created_by)}
              {` on ${formatDate(c.created_at)}`} · used by everyone in {project.name}
            </>
          )
        }
      />
      {!isAdmin && (
        <p className="flex items-start gap-2">
          <Lock aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
          You can see this connection; only admins change it.
          {admins && ` Admin: ${admins}.`}
        </p>
      )}
    </>
  );
}
