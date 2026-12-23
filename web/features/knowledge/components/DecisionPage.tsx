"use client";

// One decision (ADR 0017 §2, §5; DESIGN.md, Knowledge base's decision page): the decision as the focus
// card, what it relied on (the versions it was decided against, as stored), the requests that reuse
// it, its history, then Retire or supersede. Only a confirmed decision has the Retire card (the API
// answers 409 to a stated, disputed or superseded one). After a retire, focus returns to the headline and the result is
// said politely.
import { useRef, useState } from "react";
import { EmptyState } from "@/ui/empty-state";
import { TextLink } from "@/ui/link";
import { Page, PageHeader } from "@/ui/page";
import { replacements, retirable } from "../decisions";
import { kbHref } from "../helpers";
import { useKbDecision } from "../hooks";
import { useHeadlineFocus } from "../useHeadlineFocus";
import { Crumbs } from "./Crumbs";
import { DecisionFocusCard } from "./DecisionFocusCard";
import { DecisionHistory } from "./DecisionHistory";
import { DecisionMeta } from "./DecisionMeta";
import { DecisionPageSkeleton } from "./DecisionPage.skeleton";
import { QueryFailed } from "./QueryFailed";
import { ReliedOnCard } from "./ReliedOnCard";
import { RetireCard } from "./RetireCard";
import { RetireDialog } from "./RetireDialog";
import { ReusedInCard } from "./ReusedInCard";

export function DecisionPage({ id }: { id: string }) {
  const query = useKbDecision(id);
  const title = useRef<HTMLHeadingElement>(null);
  const [dialog, setDialog] = useState<"retire" | "supersede" | null>(null);
  const [said, setSaid] = useState("");
  const refocus = useHeadlineFocus(title, {
    loaded: query.data?.decision.id,
    dialogOpen: dialog !== null,
  });
  if (query.isPending)
    return (
      <Page width="flow" busy>
        <DecisionPageSkeleton />
      </Page>
    );
  if (query.isError)
    return (
      <Page width="flow">
        <PageHeader title="Decision" crumbs={<Crumbs tab="decisions" />} />
        <QueryFailed
          error={query.error}
          retry={() => void query.refetch()}
          title="This decision didn't load"
          notFound={
            <EmptyState
              title="This decision doesn't exist"
              action={<TextLink href={kbHref({ tab: "decisions" })}>Back to Decisions</TextLink>}
            >
              No decision in this org has the ID {id}.
            </EmptyState>
          }
        />
      </Page>
    );
  const data = query.data;
  const d = data.decision;
  const candidates = replacements(data);
  return (
    <Page width="flow">
      <PageHeader
        crumbs={<Crumbs tab="decisions" />}
        titleRef={title}
        title={d.value}
        meta={<DecisionMeta data={data} />}
      />
      <p role="status" className="sr-only">
        {said}
      </p>
      <DecisionFocusCard data={data} />
      <ReliedOnCard data={data} />
      <ReusedInCard data={data} />
      <DecisionHistory data={data} />
      {retirable(d.status) && (
        <RetireCard
          department={d.department?.name ?? null}
          canSupersede={candidates.length > 0}
          onOpen={setDialog}
        />
      )}
      {dialog && (
        <RetireDialog
          decision={data}
          mode={dialog}
          candidates={candidates}
          onClose={() => {
            setDialog(null);
          }}
          onDone={(text) => {
            setDialog(null);
            setSaid(text);
            refocus();
          }}
        />
      )}
    </Page>
  );
}
