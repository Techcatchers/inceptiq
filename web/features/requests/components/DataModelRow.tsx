// One data model (DESIGN.md data-model-row): its path, linking to the file at the snapshot commit when
// the code plugin gave a `url` (never built here), a repo badge when the list mixes repos, and why the
// index matched it.
import type { ReactNode } from "react";
import { Badge } from "@/ui/badge";
import { TextLink } from "@/ui/link";
import { commitOf, matchedBy, repoName } from "../impact";
import type { DataModel, Impact } from "../impact-schemas";
import { FilePath } from "./FilePath";

/** "Matches commission, credit" (the terms in ink), or "Close in meaning to the request". */
function whyLine(model: DataModel): ReactNode {
  const { words } = matchedBy(model.why);
  if (words.length === 0)
    return model.why.some((w) => w.kind === "semantic") ? (
      <p className="text-ink-muted">Close in meaning to the request</p>
    ) : null;
  return (
    <p className="text-ink-muted">
      Matches{" "}
      {words.map((term, i) => (
        <span key={term}>
          {i > 0 && ", "}
          <span className="text-ink font-medium">{term}</span>
        </span>
      ))}
    </p>
  );
}

export function DataModelRow({
  model,
  impact,
  badge,
}: {
  model: DataModel;
  impact: Impact;
  badge: boolean;
}) {
  const commit = commitOf(impact, model.object);
  const path = <FilePath path={model.path} />;
  return (
    <li className="border-hairline grid gap-0.5 border-t py-2 first:border-t-0 first:pt-0">
      <span className="flex min-w-0 items-center gap-2">
        {model.url ? (
          <TextLink
            href={model.url}
            external
            label={`${model.path}${commit ? ` at ${commit.slice(0, 7)}` : ""}, opens in a new tab`}
            className="flex min-h-6 min-w-0 items-center no-underline"
          >
            {path}
          </TextLink>
        ) : (
          path
        )}
        {badge && <Badge className="ml-auto shrink-0">{repoName(model.object)}</Badge>}
      </span>
      {whyLine(model)}
    </li>
  );
}
