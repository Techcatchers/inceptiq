// Nothing to pick (approved states table): the account can't read any repos or models. The account
// card above has "Sign in again"; where the catalog names a vendor page for granting more, it's here.
import { ButtonLink } from "@/ui/button";
import { EmptyState } from "@/ui/empty-state";
import { ExternalLink } from "@/ui/icons";
import type { Connection } from "../api";
import { connectReads } from "../helpers";

export function ScopeEmpty({ connection }: { connection: Connection }) {
  const reads = connectReads(connection.plugin_id);
  // Note: the vendor's page is the connection's manage_url; without one there's nothing to link.
  const grant = reads.grantMore && connection.manage_url;
  return (
    <EmptyState
      title={`This account can't read any ${reads.many}`}
      action={
        grant && (
          <ButtonLink variant="secondary" href={grant}>
            {reads.grantMore}
            <ExternalLink aria-hidden="true" />
          </ButtonLink>
        )
      }
    >
      {reads.empty}
    </EmptyState>
  );
}
