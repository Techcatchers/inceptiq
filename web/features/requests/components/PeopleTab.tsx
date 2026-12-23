"use client";

// People (approved screen 5; ADR 0014 §6): computed by routing from the questions' departments and the
// risk policy. Who signs off, who else is involved, and who isn't (behind Show more, with why). "By
// policy" is a department a risk floor brought in. Code owners (Responsible) are unavailable until the
// code graph exists.
import { EmptyState } from "@/ui/empty-state";
import { ShowMore } from "@/ui/show-more";
import { groupPeople } from "../helpers";
import { usePeopleOnCr } from "../hooks";
import type { Cr, PersonOnCr } from "../schemas";
import { PersonCard } from "./PersonCard";
import { TabError } from "./TabError";
import { TabIntro } from "./TabIntro";
import { TabPanelsSkeleton } from "./TabPanels.skeleton";

const grid = "gap-card-gap grid sm:grid-cols-2";

function key(p: PersonOnCr) {
  // A code owner outside the org or a CODEOWNERS team has no person or department: its reason (the
  // name and the paths) tells it apart.
  return `${p.kind}-${p.department?.id ?? "none"}-${p.person?.id ?? "nobody"}-${p.reason}`;
}

export function PeopleTab({ id, cr }: { id: string; cr: Cr | undefined }) {
  const people = usePeopleOnCr(id);
  if (people.isPending) return <TabPanelsSkeleton />;
  if (people.isError) {
    return <TabError what="People" error={people.error} onRetry={() => void people.refetch()} />;
  }
  if (people.data.length === 0) {
    return (
      <EmptyState title="Nobody routed yet">
        People show here once LOGIQ asks its questions.
      </EmptyState>
    );
  }
  const { signs, also, notInvolved } = groupPeople(people.data);
  return (
    <>
      <TabIntro>Computed from the questions&apos; departments and the risk policy</TabIntro>
      {signs.length > 0 && (
        <section aria-labelledby="signs-h" className="grid gap-3">
          <h2 id="signs-h" className="text-meta text-ink-muted font-medium">
            Sign off · {signs.length}
          </h2>
          <ul className={grid}>
            {signs.map((p) => (
              <PersonCard key={key(p)} person={p} />
            ))}
          </ul>
        </section>
      )}
      {also.length > 0 && (
        <section aria-labelledby="also-h" className="grid gap-3">
          <h2 id="also-h" className="text-meta text-ink-muted font-medium">
            Also involved · {also.length}
          </h2>
          <ul className={grid}>
            {also.map((p) => (
              <PersonCard key={key(p)} person={p} />
            ))}
          </ul>
        </section>
      )}
      {cr?.unavailable.responsible && (
        <p className="text-meta text-ink-muted">
          Code owners (Responsible) aren&apos;t readable yet: they come from the indexed
          repositories.
        </p>
      )}
      {notInvolved.length > 0 && (
        <ShowMore label={`Show ${String(notInvolved.length)} not involved`}>
          <p className="text-meta text-ink-muted mb-3">Illustrative · computed by routing</p>
          <ul className={grid}>
            {notInvolved.map((p) => (
              <PersonCard key={key(p)} person={p} muted />
            ))}
          </ul>
        </ShowMore>
      )}
    </>
  );
}
