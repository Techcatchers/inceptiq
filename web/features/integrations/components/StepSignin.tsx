// "Sign in with …" (approved OAuth delta, screen 3, for every plugin): what the sign-in grants (the
// catalog's lines) and whose account to use, then the vendor's page in this tab. GitHub's install hop,
// the first time, happens on GitHub inside this step (ADR 0003 §4). The device code is parked with
// Anaplan's device grant (ADR 0003 §5), so there's no "Use a code" here. A plugin that also takes a
// pasted token (ADR 0019 §11) adds a quiet link under the grants; the sign-in stays the primary.
import { Card, CardBody, CardFooter, CardHeader } from "@/ui/card";
import { ButtonLink } from "@/ui/button";
import { ArrowRight, Users } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import type { Project } from "@/features/profile/api";
import { connectReads, signInName } from "../helpers";
import { useManifests } from "../hooks";
import { offersToken, signsIn, tokenCopy, tokenHref } from "../token-helpers";
import { ConnectButton } from "./ConnectButton";
import { FocusTitle } from "./FocusTitle";
import { StepToken } from "./StepToken";

interface Props {
  plugin: string;
  project: Project;
  /** The URL asks for the token form (`&with=token`). */
  token: boolean;
}

export function StepSignin({ plugin, project, token }: Props) {
  const name = signInName(plugin);
  const reads = connectReads(plugin);
  const manifests = useManifests().data;
  const offered = offersToken(plugin, manifests);
  const signIn = signsIn(plugin, manifests);
  if (offered && (token || !signIn))
    return <StepToken plugin={plugin} project={project} signIn={signIn} />;
  return (
    <Card variant="focus">
      <CardHeader>
        <FocusTitle>Sign in with {name}</FocusTitle>
      </CardHeader>
      <CardBody className="gap-4">
        <p className="max-w-[62ch]">
          You&apos;ll sign in on {name} and approve read-only access. {name} then sends you back
          here to pick {reads.many}.
        </p>
        <ul className="grid gap-2">
          {reads.grants.map(({ icon: Icon, text }) => (
            <li key={text} className="flex items-start gap-2">
              <Icon aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
              {text}
            </li>
          ))}
          <li className="flex items-start gap-2">
            <Users aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
            <span>
              Everyone in {project.name} uses this connection, so sign in with the account the
              project should read as.
            </span>
          </li>
        </ul>
        {offered && (
          <p>
            <TextLink href={tokenHref(plugin)}>
              Use a {tokenCopy(plugin)?.secret.label.toLowerCase()} instead
            </TextLink>
          </p>
        )}
      </CardBody>
      <CardFooter>
        <ButtonLink variant="ghost" href="/integrations/">
          Cancel
        </ButtonLink>
        <span className="flex flex-wrap items-center justify-end gap-2">
          <ConnectButton projectId={project.id} plugin={plugin} variant="primary">
            Sign in with {name}
            <ArrowRight aria-hidden="true" />
          </ConnectButton>
        </span>
      </CardFooter>
    </Card>
  );
}
