"use client";

// A row connected by a pasted token (ADR 0019 §11), admins only: what the token can't do, and the two
// ways on, Paste a new token (the form, the account fixed) and Sign in with <provider> instead, which
// replaces the token with a sign-in. The refused-token banner opens the same form.
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader } from "@/ui/card";
import type { Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { nounsOf, pluginName, signInName } from "../helpers";
import { useManifests } from "../hooks";
import { signsIn, tokenAccount, tokenCopy } from "../token-helpers";
import { ConnectButton } from "./ConnectButton";
import { FocusTitle } from "./FocusTitle";
import { TokenForm } from "./TokenForm";

interface Props {
  connection: Connection;
  project: Project;
  /** Only admins change it: nobody else sees this card. */
  isAdmin: boolean;
  /** Whether its form is open, shared with the failed-check banner's Paste a new token. */
  edit: { editing: boolean; setEditing: (editing: boolean) => void };
}

export function TokenCard({ connection: c, project, isAdmin, edit }: Props) {
  const { editing, setEditing: onEditing } = edit;
  const signIn = signsIn(c.plugin_id, useManifests().data);
  const copy = tokenCopy(c.plugin_id);
  if (!copy || !isAdmin) return null;
  const label = copy.secret.label.toLowerCase();
  if (editing) {
    return (
      <Card id="connection-token">
        <CardHeader>
          <FocusTitle>Paste a new token</FocusTitle>
        </CardHeader>
        <TokenForm
          projectId={project.id}
          pluginId={c.plugin_id}
          projectName={project.name}
          copy={copy}
          fixed={tokenAccount(c)}
          back={
            <Button
              variant="secondary"
              onPress={() => {
                onEditing(false);
              }}
            >
              Cancel
            </Button>
          }
          onSaved={() => {
            onEditing(false);
          }}
        />
      </Card>
    );
  }
  return (
    <Card id="connection-token">
      <CardHeader>
        <h2 className="text-title font-semibold">{copy.secret.label}</h2>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          INCEPTIQ reads {pluginName(c.plugin_id)} as the person who made this {label}. It
          can&apos;t renew the token or see when it expires: paste a new one before it does
          {signIn ? (
            <>, or sign in with {signInName(c.plugin_id)} instead, which refreshes by itself.</>
          ) : (
            "."
          )}
        </p>
      </CardBody>
      <CardFooter>
        <span className="text-meta text-ink-muted">
          The {nounsOf(c.plugin_id).many} in use stay as they are.
        </span>
        <span className="flex flex-wrap items-center justify-end gap-2">
          {signIn && (
            <ConnectButton projectId={project.id} plugin={c.plugin_id} variant="ghost" reconnect>
              Sign in with {signInName(c.plugin_id)} instead
            </ConnectButton>
          )}
          <Button
            variant="secondary"
            onPress={() => {
              onEditing(true);
            }}
          >
            Paste a new token
          </Button>
        </span>
      </CardFooter>
    </Card>
  );
}
