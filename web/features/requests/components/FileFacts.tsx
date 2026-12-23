// A file card's footer: its top author (as named in the profile), its teams, the authors nobody has
// placed yet (linking to the question that asks), its tests and its fix commits this year, then the
// decisions LOGIQ raised from its functions (D1, D3a). Null is unmeasured, so it says nothing; an
// empty test list says "No tests"; a file with no decision has no tag (never guessed). Under an area
// (`line`) it's one ruled meta line in the card, not a footer.
import type { ReactNode } from "react";
import { Avatar } from "@/ui/avatar";
import { CardFooter } from "@/ui/card";
import { TriangleAlert } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { crHref } from "../helpers";
import { count, factsOf } from "../impact";
import type { ImpactFile } from "../impact-schemas";

export function FileFacts({
  file,
  crId,
  line = false,
}: {
  file: ImpactFile;
  crId: string;
  line?: boolean;
}) {
  const items = factItems(file, crId);
  if (!items) return null;
  return line ? (
    <div className="border-hairline px-card-x text-meta text-ink-muted flex flex-wrap items-center gap-x-4 gap-y-1 border-t py-2.5">
      {items}
    </div>
  ) : (
    <CardFooter className="text-meta text-ink-muted justify-start">{items}</CardFooter>
  );
}

/** The facts, or null when nothing was measured. */
function factItems(file: ImpactFile, crId: string): ReactNode {
  const facts = factsOf(file);
  const author = facts.author && (facts.author.person?.display_name ?? facts.author.name);
  const tags = file.decisions;
  if (
    ![author, facts.teams.length, facts.unknown, facts.tests, facts.fixes, tags.length].some(
      Boolean,
    )
  )
    return null;
  return (
    <>
      {author && (
        <span className="inline-flex items-center gap-1.5">
          <Avatar name={author} size="sm" />
          {author} · most commits
        </span>
      )}
      {facts.teams.map((team) => (
        <span key={team} translate="no" className="font-mono">
          {team}
        </span>
      ))}
      {facts.unknown > 0 && (
        <TextLink href={crHref(crId, "foryou")}>
          {count(facts.unknown, "author")} not in the profile
        </TextLink>
      )}
      {facts.tests && (
        <span className="inline-flex items-center gap-1">
          {facts.tests === "No tests" && (
            <TriangleAlert aria-hidden="true" className="text-warning size-3.5" />
          )}
          {facts.tests}
        </span>
      )}
      {facts.fixes && <span>{facts.fixes}</span>}
      {tags.length > 0 && (
        <ul aria-label="Decisions raised from this file" className="ml-auto flex flex-wrap gap-1">
          {tags.map((tag) => (
            <li
              key={tag.question_id}
              className="text-tag bg-surface-muted text-ink rounded-sm px-1.5 py-0.5 font-mono font-medium"
            >
              {tag.label}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
