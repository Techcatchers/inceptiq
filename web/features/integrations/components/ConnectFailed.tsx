// A failed return from the vendor (approved OAuth delta: declined, owner approval pending, couldn't
// finish): what happened, that nothing was stored, and the way forward. A plugin that takes a pasted
// token offers it here too (ADR 0019 §11), for a tenant that needs an administrator's approval.
import { ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import type { Project } from "@/features/profile/api";
import { TextLink } from "@/ui/link";
import { connectError } from "../helpers";
import { useManifests } from "../hooks";
import { offersToken, tokenCopy, tokenHref } from "../token-helpers";
import { ConnectButton } from "./ConnectButton";
import { FocusTitle } from "./FocusTitle";
import { OwnerNote } from "./OwnerNote";

interface Props {
  plugin: string;
  code: string;
  project: Project;
}

export function ConnectFailed({ plugin, code, project }: Props) {
  const copy = connectError(plugin, code);
  const token = offersToken(plugin, useManifests().data) ? tokenCopy(plugin) : undefined;
  return (
    <Card variant="focus">
      <CardHeader>
        <FocusTitle>{copy.title}</FocusTitle>
        <span className="text-meta ml-auto">
          {copy.retry ? (
            <StatusLabel tone="bad">Not connected</StatusLabel>
          ) : (
            <StatusLabel tone="waiting">Approval pending</StatusLabel>
          )}
        </span>
      </CardHeader>
      <CardBody className="gap-3">
        <p className="max-w-[62ch]">{copy.body}</p>
        {token && (
          <p className="max-w-[62ch]">
            {token.failed}{" "}
            <TextLink href={tokenHref(plugin)}>
              use a {token.secret.label.toLowerCase()} instead
            </TextLink>
            .
          </p>
        )}
      </CardBody>
      <CardFooter>
        <ButtonLink variant="ghost" href="/integrations/">
          Back to Integrations
        </ButtonLink>
        <span className="flex flex-wrap items-center justify-end gap-2">
          {copy.retry ? (
            <ConnectButton projectId={project.id} plugin={plugin} variant="primary">
              {copy.retry}
            </ConnectButton>
          ) : (
            <OwnerNote />
          )}
        </span>
      </CardFooter>
    </Card>
  );
}
