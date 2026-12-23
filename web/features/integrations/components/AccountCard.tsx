// "Connected as … · <where>" before the picker (approved OAuth delta, screen 3, for every plugin), with
// "Sign in again" right there, so a wrong account, or a client's tenant, is caught before anything is
// chosen (ADR 0003 §5). The labels are the catalog's; the account and where come from the API, which
// sends them to admins only, as the flow is. A pasted token's row (ADR 0019 §11) names the token and
// the account it reads, and goes back to the token form in place of "Sign in again".
import { Card, CardBody, CardFooter, CardHeader } from "@/ui/card";
import { CircleCheck, TriangleAlert } from "@/ui/icons";
import type { Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { connectReads, placeLabel, pluginName } from "../helpers";
import { isTickets } from "../tickets-helpers";
import { isTokenRow } from "../token-helpers";
import { ConnectButton } from "./ConnectButton";
import { TokenAccountCard } from "./TokenAccountCard";

export function AccountCard({ connection, project }: { connection: Connection; project: Project }) {
  if (isTokenRow(connection)) return <TokenAccountCard connection={connection} />;
  const { where: label, unknown, wrong } = connectReads(connection.plugin_id).account;
  const { account, tenant: where } = connection;
  return (
    <Card>
      <CardHeader>
        <h2 className="text-title flex items-start gap-2 font-semibold [overflow-wrap:anywhere]">
          <CircleCheck aria-hidden="true" className="text-success mt-1 size-4 shrink-0" />
          <span>
            Connected as {account ?? "your account"}
            {where && ` · ${label.prefix} ${where}`}
          </span>
        </h2>
      </CardHeader>
      <CardBody>
        <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-[9rem_minmax(0,1fr)]">
          <dt className="text-ink-muted">{pluginName(connection.plugin_id)} account</dt>
          <dd className="min-w-0 [overflow-wrap:anywhere]">
            {/* A login is code; Jira's account is the person's display name. */}
            {isTickets(connection.plugin_id) ? (
              <span translate="no">{account ?? "–"}</span>
            ) : (
              <code translate="no">{account ?? "–"}</code>
            )}
          </dd>
          <dt className="text-ink-muted">{placeLabel(connection)}</dt>
          <dd className="min-w-0 [overflow-wrap:anywhere]">
            {where ? (
              <span translate="no">{where}</span>
            ) : !unknown ? (
              "–"
            ) : (
              <span className="text-warning flex items-start gap-2">
                <TriangleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                {unknown}
              </span>
            )}
          </dd>
        </dl>
      </CardBody>
      <CardFooter>
        <span className="text-meta text-ink-muted">{wrong}</span>
        <span className="flex flex-wrap items-center justify-end gap-2">
          <ConnectButton projectId={project.id} plugin={connection.plugin_id} variant="ghost">
            Sign in again
          </ConnectButton>
        </span>
      </CardFooter>
    </Card>
  );
}
