"use client";

// "Ask an admin to reconnect" (approved OAuth delta, screens 4 and 5), for everyone but admins, only
// while the sign-in needs reconnecting. The API records the request; nobody is notified, but admins read
// it in the reconnect banners. What this shows afterwards comes only from that record ("You asked … at
// …", or who else did), never from this browser.
import { messageOf } from "@/lib/api/client";
import { useIdentity } from "@/lib/auth/identity";
import { Button } from "@/ui/button";
import { Check } from "@/ui/icons";
import type { Person } from "@/features/profile/api";
import type { Connection } from "../api";
import { requestLine } from "../helpers";
import { useRequestReconnect } from "../hooks";

interface Props {
  connection: Connection;
  projectId: string;
  people: Person[];
}

export function AskAdmin({ connection, projectId, people }: Props) {
  const me = useIdentity()?.user ?? null;
  const ask = useRequestReconnect(projectId, connection.id);
  const line = requestLine(connection, { people, me, isAdmin: false });
  return (
    <span role="status" className="flex flex-wrap items-center gap-x-3 gap-y-2">
      {line ? (
        <span className="flex items-center gap-2">
          <Check aria-hidden="true" className="text-success size-4 shrink-0" />
          {line}
        </span>
      ) : (
        <>
          <Button
            variant="secondary"
            // Not isPending: its spinner is an img labelled by an id that goes before it does.
            isDisabled={ask.isPending}
            onPress={() => {
              ask.mutate();
            }}
          >
            Ask an admin to reconnect
          </Button>
          {ask.isPending && <span className="text-meta text-ink-muted">Sending…</span>}
          {ask.isError && (
            <span className="text-meta text-danger">
              The request wasn&apos;t sent. {messageOf(ask.error)}
            </span>
          )}
        </>
      )}
    </span>
  );
}
