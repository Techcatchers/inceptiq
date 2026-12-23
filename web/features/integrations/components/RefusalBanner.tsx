// A refused credentials form (approved database-connect design): one danger banner, the card body's
// last element. It takes focus (the form moves it here), and the fields it names point at it with
// aria-errormessage. `role_can_write` lists the privileges found and opens the read-only user's script.
import type { Ref } from "react";
import { Banner } from "@/ui/banner";
import type { Engine } from "../database-helpers";
import type { Refusal } from "../database-refusals";
import { ScriptBlock } from "./ScriptBlock";
import { Words } from "./Words";

export const REFUSAL_ID = "db-refusal";

interface Props {
  refusal: Refusal;
  engine: Engine;
  database: string;
  ref: Ref<HTMLDivElement>;
}

export function RefusalBanner({ refusal, engine, database, ref }: Props) {
  return (
    <Banner tone="danger" title={refusal.title} id={REFUSAL_ID} focusRef={ref} tabIndex={-1}>
      <p>
        <Words words={refusal.body} />
      </p>
      {refusal.privileges.length > 0 && (
        <ul aria-label="Privileges found" className="flex flex-wrap gap-1.5">
          {refusal.privileges.map((p) => (
            <li
              key={p}
              translate="no"
              className="text-tag bg-card text-ink rounded-sm px-1.5 py-0.5 font-mono"
            >
              {p}
            </li>
          ))}
        </ul>
      )}
      {refusal.script && (
        <>
          <p>Make a read-only user with this script, then enter it above.</p>
          <ScriptBlock engine={engine} database={database} open />
        </>
      )}
    </Banner>
  );
}
