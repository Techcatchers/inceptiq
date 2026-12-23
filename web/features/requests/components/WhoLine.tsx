// A request row's line 3, on Involved and Archived: who raised it, then what it involves. Under a
// 30rem card Involves takes its own line, its `·` hidden, as the time and ID do on line 2.
import { DOT } from "../helpers";
import type { CrSummary } from "../list-schemas";

const AND = new Intl.ListFormat("en-GB", { type: "conjunction" });

export function WhoLine({ cr }: { cr: CrSummary }) {
  const raised = cr.raised_by && `Raised by ${cr.raised_by.display_name}`;
  const involves =
    cr.departments.length > 0 && `Involves ${AND.format(cr.departments.map((d) => d.name))}`;
  if (!raised && !involves) return null;
  return (
    <p className="text-meta text-ink-muted col-span-full mt-0.5 pl-5">
      {raised && <span>{raised}</span>}
      {involves && (
        <span className="@max-[30rem]:block">
          {raised && <span className="@max-[30rem]:hidden">{DOT}</span>}
          {involves}
        </span>
      )}
    </p>
  );
}
