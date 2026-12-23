"use client";

// The sign-in step's token form (ADR 0019 §11), from "Use a personal access token instead": the
// card's body swapped for the form, with the way back to the sign-in. Where the deployment has no
// app for the sign-in, the form is the step, and the way out is Cancel. Saving goes to the scope step.
import { useRouter } from "next/navigation";
import { ButtonLink } from "@/ui/button";
import { Card, CardHeader } from "@/ui/card";
import type { Project } from "@/features/profile/api";
import { connectHref, signInName } from "../helpers";
import { tokenCopy } from "../token-helpers";
import { FocusTitle } from "./FocusTitle";
import { TokenForm } from "./TokenForm";

interface Props {
  plugin: string;
  project: Project;
  /** The deployment offers the sign-in, so the way back goes to it. */
  signIn: boolean;
}

export function StepToken({ plugin, project, signIn }: Props) {
  const router = useRouter();
  const copy = tokenCopy(plugin);
  if (!copy) return null;
  return (
    <Card variant="focus">
      <CardHeader>
        <FocusTitle>Connect with a {copy.secret.label.toLowerCase()}</FocusTitle>
      </CardHeader>
      <TokenForm
        projectId={project.id}
        pluginId={plugin}
        projectName={project.name}
        copy={copy}
        fixed={null}
        back={
          signIn ? (
            <ButtonLink variant="ghost" href={connectHref(plugin, "signin")}>
              Back to {signInName(plugin)} sign-in
            </ButtonLink>
          ) : (
            <ButtonLink variant="ghost" href="/integrations/">
              Cancel
            </ButtonLink>
          )
        }
        onSaved={() => {
          router.push(connectHref(plugin, "scope"));
        }}
      />
    </Card>
  );
}
