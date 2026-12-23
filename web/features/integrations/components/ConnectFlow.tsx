"use client";

// Connect a plugin to a project (approved OAuth delta, screen 3, for every plugin): a full page, not a
// modal. Sign in on the vendor (GitHub's install hop, the first time, included), check the account and
// pick what the project uses, connected. The vendor's page is theirs; this page is the steps around it,
// and the callback's return (`project=`, plus `error=` when it failed). Admins only. With no project
// chosen in this tab (and more than one), it asks for one on Home first.
import { useEffect } from "react";
import { useCanEdit } from "@/lib/auth/can";
import { useDocumentTitle } from "@/lib/title";
import { NeedsProject } from "@/ui/needs-project";
import { Page, PageHeader } from "@/ui/page";
import { VerticalStepper } from "@/ui/vertical-stepper";
import type { Project } from "@/features/profile/api";
import { useCurrentProject } from "@/features/profile/hooks";
import { isCredentials } from "../database-helpers";
import { flowSteps, pluginName, type View } from "../helpers";
import { ConnectBlocked } from "./ConnectBlocked";
import { ConnectFailed } from "./ConnectFailed";
import { ConnectFlowSkeleton } from "./ConnectFlow.skeleton";
import { IntegrationsCrumbs } from "./IntegrationsCrumbs";
import { StepDone } from "./StepDone";
import { StepCredentials } from "./StepCredentials";
import { StepScope } from "./StepScope";
import { StepSignin } from "./StepSignin";

type ConnectView = Extract<View, { kind: "connect" }>;

function body({ plugin, step, error, token }: ConnectView, project: Project) {
  if (error) return <ConnectFailed plugin={plugin} code={error} project={project} />;
  if (step === "signin") {
    return isCredentials(plugin) ? (
      <StepCredentials plugin={plugin} project={project} />
    ) : (
      <StepSignin plugin={plugin} project={project} token={token} />
    );
  }
  if (step === "scope") return <StepScope plugin={plugin} project={project} />;
  return <StepDone plugin={plugin} project={project} />;
}

export function ConnectFlow({ view }: { view: ConnectView }) {
  const { plugin, step, error } = view;
  const isAdmin = useCanEdit("Integration");
  const { project: current, projects, pending, needsChoice, select } = useCurrentProject();
  const project = projects.find((p) => p.id === view.projectId) ?? current;
  const name = pluginName(plugin);
  useDocumentTitle(project ? [project.name, "Integrations"] : null);

  // The callback names the project it connected: make it the current one, so the frame agrees.
  useEffect(() => {
    if (project && project.id !== current?.id) select(project);
  }, [project, current, select]);

  // Until projects load, "no project" isn't known: show the flow's shape, not "Create a project first".
  if (isAdmin && pending) {
    return (
      <Page width="flow" busy>
        <ConnectFlowSkeleton steps={3} />
        <p className="sr-only">Loading…</p>
      </Page>
    );
  }
  if (isAdmin && !project && needsChoice) {
    return (
      <Page width="flow">
        <PageHeader title={<>Connect {name}</>} />
        <NeedsProject noun="Integrations" />
      </Page>
    );
  }
  if (!isAdmin || !project) return <ConnectBlocked isAdmin={isAdmin} name={name} />;
  const steps = flowSteps(plugin, { step, failed: Boolean(error), projectName: project.name });
  return (
    <Page width="flow">
      <PageHeader
        crumbs={<IntegrationsCrumbs projectName={project.name} plugin={plugin} />}
        project={project}
        title={
          <>
            Connect {isCredentials(plugin) ? "a database" : name} to {project.name}
          </>
        }
      />
      <div className="tablet:grid-cols-[13rem_minmax(0,1fr)] grid items-start gap-x-8 gap-y-4">
        <VerticalStepper label={`Connect ${name}, ${String(steps.length)} steps`} steps={steps} />
        <div className="gap-card-gap grid min-w-0">{body(view, project)}</div>
      </div>
    </Page>
  );
}
