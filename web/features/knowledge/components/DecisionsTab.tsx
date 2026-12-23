"use client";

// Decisions (ADR 0017 §2, §9): the org's, since a decision is reused across projects. In force ·
// Superseded · Retired as a toggle with counts, a search (key, words or request) and "This project's
// requests", which keeps those decided or reused on the project's requests; the counts follow both.
// All of it lives in the URL and filters in place. Show more adds 50 and moves focus to the first new
// row; the status line says the scope and how many show, politely.
import { useRouter, useSearchParams } from "next/navigation";
import { useRef } from "react";
import { useOrg } from "@/features/profile/hooks";
import { RowList } from "@/ui/row-list";
import { ToggleGroup } from "@/ui/toggle-group";
import { DECISION_STATES, decisionsStatus, decisionStateFrom, stateItems } from "../decisions";
import { kbHref, listState, searchable } from "../helpers";
import { useDecisionCounts, useKbDecisions } from "../hooks";
import { useMoreFocus } from "@/ui/use-more-focus";
import { useSearchText } from "@/ui/use-search-text";
import { DecisionFilters } from "./DecisionFilters";
import { DecisionResults } from "./DecisionResults";
import { hasFooter, MoreFooter } from "./MoreFooter";

function useDecisionsUrl() {
  const params = useSearchParams();
  const router = useRouter();
  const now = {
    state: decisionStateFrom(params.get("status")),
    proj: params.get("proj") === "1",
    q: params.get("q") ?? "",
  };
  const go = (next: Partial<typeof now>) => {
    const to = { ...now, ...next };
    router.replace(
      kbHref({
        tab: "decisions",
        status: to.state === "in_force" ? null : to.state,
        proj: to.proj ? 1 : null,
        q: to.q.trim(),
      }),
      { scroll: false },
    );
  };
  return { ...now, go };
}

export function DecisionsTab({ project }: { project: { id: string; name: string } }) {
  const { state, proj, q, go } = useDecisionsUrl();
  const [text, setText] = useSearchText(q, (next) => {
    go({ q: next });
  });
  const scope = { q: searchable(q) ? q.trim() : null, projectId: proj ? project.id : null };
  const which = DECISION_STATES.find((s) => s.id === state) ?? DECISION_STATES[0];
  const query = useKbDecisions({ ...scope, statuses: [...which.statuses] });
  const others = useDecisionCounts(scope, state);
  const counts = { ...others, [state]: query.isSuccess ? query.total : undefined };
  const org = useOrg().data?.name;
  const list = useRef<HTMLDivElement>(null);
  const markFocus = useMoreFocus(list, query.rows.length, {
    failed: query.isFetchNextPageError,
    resetOn: JSON.stringify([state, scope]),
  });
  const status = decisionsStatus({
    total: query.total,
    shown: query.rows.length,
    state,
    where: proj ? { project: project.name } : { org },
  });
  return (
    <div ref={list}>
      <RowList
        title="Decisions"
        headingId="kb-decisions"
        busy={query.isPending}
        meta={
          <ToggleGroup
            label="Which decisions"
            selected={state}
            items={stateItems(counts)}
            onSelect={(next) => {
              go({ state: next });
            }}
          />
        }
        line={
          <div className="mt-2 grid gap-3">
            <DecisionFilters
              text={text}
              onText={setText}
              project={proj}
              onProject={(on) => {
                go({ proj: on });
              }}
            />
            <p role="status" className="text-meta text-ink-muted min-h-lh">
              {query.isSuccess && status}
            </p>
          </div>
        }
        footer={
          hasFooter(query) && (
            <MoreFooter
              query={query}
              onMore={() => {
                markFocus(query.rows.length);
              }}
            />
          )
        }
      >
        <DecisionResults
          state={listState(query)}
          error={query.error}
          retry={() => void query.refetch()}
          rows={query.rows}
          q={scope.q}
          which={state}
          projectName={proj ? project.name : null}
        />
      </RowList>
    </div>
  );
}
