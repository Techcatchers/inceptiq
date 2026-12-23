// "Connected with a personal access token · Organization …" before the scope step's picker (ADR 0019
// §11): the token's row in place of "Connected as …", and the way back to the token form.
import { ButtonLink } from "@/ui/button";
import { Card, CardFooter, CardHeader } from "@/ui/card";
import { CircleCheck } from "@/ui/icons";
import type { Connection } from "../api";
import { tokenAccount, tokenCopy, tokenHref } from "../token-helpers";

export function TokenAccountCard({ connection }: { connection: Connection }) {
  const copy = tokenCopy(connection.plugin_id);
  const account = tokenAccount(connection);
  return (
    <Card>
      <CardHeader>
        <h2 className="text-title flex items-start gap-2 font-semibold [overflow-wrap:anywhere]">
          <CircleCheck aria-hidden="true" className="text-success mt-1 size-4 shrink-0" />
          <span>
            Connected with a {copy?.secret.label.toLowerCase()}
            {account && ` · ${copy?.account.label ?? ""} ${account}`}
          </span>
        </h2>
      </CardHeader>
      <CardFooter>
        <span className="text-meta text-ink-muted">Wrong {copy?.account.label.toLowerCase()}?</span>
        <span className="flex flex-wrap items-center justify-end gap-2">
          <ButtonLink variant="ghost" href={tokenHref(connection.plugin_id)}>
            Use another token
          </ButtonLink>
        </span>
      </CardFooter>
    </Card>
  );
}
