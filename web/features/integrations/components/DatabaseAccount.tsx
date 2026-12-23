// The account card for a database (approved database-connect design): "Connected as <user> ·
// <host:port/database>", or "Connected to <file> · <size>", with its facts, before the table picker,
// so a wrong database is caught before anything is chosen. "Change details" goes back to step 1 with
// the form filled.
import { ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader } from "@/ui/card";
import { CircleCheck } from "@/ui/icons";
import { usePeople } from "@/features/profile/hooks";
import type { Connection } from "../api";
import { sizeWords } from "../database-helpers";
import { connectHref } from "../helpers";
import { DatabaseFacts } from "./DatabaseFacts";

export function DatabaseAccount({ connection: c }: { connection: Connection }) {
  const people = usePeople().data ?? [];
  const credentials = c.credentials;
  const file = credentials?.file;
  return (
    <Card>
      <CardHeader>
        <h2 className="text-title flex items-start gap-2 font-semibold [overflow-wrap:anywhere]">
          <CircleCheck aria-hidden="true" className="text-success mt-1 size-4 shrink-0" />
          {file ? (
            <span>
              Connected to <code translate="no">{file.name}</code> · {sizeWords(file.size)}
            </span>
          ) : (
            <span>
              Connected as <code translate="no">{c.account ?? "–"}</code>
              {c.tenant && (
                <>
                  {" · "}
                  <code translate="no">{c.tenant}</code>
                </>
              )}
            </span>
          )}
        </h2>
      </CardHeader>
      {credentials && (
        <CardBody>
          <DatabaseFacts
            connection={c}
            credentials={credentials}
            people={people}
            variant="account"
          />
        </CardBody>
      )}
      <CardFooter>
        <span className="text-meta text-ink-muted">{file ? "Wrong file?" : "Wrong database?"}</span>
        <ButtonLink variant="ghost" href={connectHref(c.plugin_id, "signin")}>
          Change details
        </ButtonLink>
      </CardFooter>
    </Card>
  );
}
