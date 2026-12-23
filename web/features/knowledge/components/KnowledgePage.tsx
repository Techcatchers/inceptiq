"use client";

// /knowledge/ (ADR 0017 §1, §9): admins only. The query string holds the view (a static export has no
// runtime segments): a tab, or one entry, decision, contract version or source. Anyone else gets the
// "For admins only" card and no data; with no project chosen, Home's ask.
import { useSearchParams } from "next/navigation";
import { useCurrentProject } from "@/features/profile/hooks";
import { useCanEdit } from "@/lib/auth/can";
import { viewFrom } from "../helpers";
import { BrowseTab } from "./BrowseTab";
import { ContractsTab } from "./ContractsTab";
import { ContractVersion } from "./ContractVersion";
import { DecisionPage } from "./DecisionPage";
import { DecisionsTab } from "./DecisionsTab";
import { EntryPage } from "./EntryPage";
import { HealthPage } from "./HealthPage";
import { KbGate } from "./KbGate";
import { KbTabs } from "./KbTabs";
import { SourcesTab } from "./SourcesTab";

export function KnowledgePage() {
  const view = viewFrom(useSearchParams());
  const admin = useCanEdit("Settings");
  const { project, pending } = useCurrentProject();
  if (!admin || !project)
    return <KbGate admin={admin} pending={pending} projectName={project?.name ?? null} />;
  const pid = project.id;
  if (view.kind === "entry") return <EntryPage projectId={pid} id={view.id} />;
  if (view.kind === "decision") return <DecisionPage id={view.id} />;
  if (view.kind === "contract")
    return <ContractVersion projectId={pid} cr={view.cr} version={view.version} />;
  if (view.kind === "source") return <HealthPage projectId={pid} connectionId={view.id} />;
  return (
    <KbTabs tab={view.tab} project={project}>
      {
        {
          sources: <SourcesTab projectId={pid} projectName={project.name} />,
          browse: <BrowseTab projectId={pid} />,
          decisions: <DecisionsTab project={project} />,
          contracts: <ContractsTab projectId={pid} />,
        }[view.tab]
      }
    </KbTabs>
  );
}
