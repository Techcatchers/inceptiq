"use client";

// How the change flows' card (DESIGN.md): the title and the view switch (The rule, the default, and
// The code path), one lede line per view, the view's panel, then what goes under both (Trace one
// scenario). Without a code path the switch hides and The rule shows alone; `empty` says what will
// show. The views are render props: `code` gets `toRule`, which switches to The rule and then focuses
// a step there (`nearest`, instantly under reduced motion). `id` and tabIndex -1 let a link elsewhere
// focus the card.
import { useEffect, useRef, type ReactNode } from "react";
import { Card, CardBody, CardHeader, CardTitle } from "./card";
import { EmptyState } from "./empty-state";
import { SegmentedTabList, TabPanel, Tabs } from "./tabs";

export type FlowView = "rule" | "code";

const VIEWS = [
  { id: "rule", label: "The rule" },
  { id: "code", label: "The code path" },
] as const;

/** A view's lede: its words, then a path or commit in mono, then the rest. */
export interface FlowLede {
  text: string;
  code: string | null;
  tail: string;
}

const CARD =
  "@container focus-visible:outline-accent outline-none focus-visible:outline-2 focus-visible:outline-offset-2";

/** Focus an element once The rule shows: a code path row's link switches to it first. */
function useFocusOnRule(view: FlowView) {
  const pending = useRef<string | null>(null);
  useEffect(() => {
    const target = pending.current && document.getElementById(pending.current);
    if (view !== "rule" || !target) return;
    pending.current = null;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    target.scrollIntoView({ block: "nearest", behavior: still ? "instant" : "smooth" });
    target.focus({ preventScroll: true });
  }, [view]);
  return (id: string) => {
    pending.current = id;
  };
}

function Lede({ lede }: { lede: FlowLede }) {
  return (
    <p className="text-ink-muted px-card-x max-w-[calc(72ch+2*var(--spacing-card-x))] pb-4">
      {lede.text}
      {lede.code && (
        <code translate="no" className="font-mono [overflow-wrap:anywhere]">
          {lede.code}
        </code>
      )}
      {lede.tail}
    </p>
  );
}

export function FlowCard({
  id,
  view,
  onView,
  hasCode,
  empty,
  lede,
  rule,
  code,
  after,
  untitled,
}: {
  id?: string;
  /** Inside a section whose heading names it ("How the change flows"): no title of its own. */
  untitled?: boolean;
  view: FlowView;
  onView: (view: FlowView) => void;
  hasCode: boolean;
  /** Neither lines nor a code path (an old simulation): say what will show. */
  empty: boolean;
  lede: FlowLede;
  rule: () => ReactNode;
  /** `toRule(id)`: switch to The rule, then focus the element with this id. */
  code: (toRule: (id: string) => void) => ReactNode;
  /** Under both views: Trace one scenario. */
  after: ReactNode;
}) {
  const focusLater = useFocusOnRule(view);
  const toRule = (target: string) => {
    focusLater(target);
    onView("rule");
  };
  const body = (
    <>
      {(!untitled || hasCode) && (
        <CardHeader className="pb-3">
          {!untitled && <CardTitle>How the change flows</CardTitle>}
          {hasCode && (
            <SegmentedTabList
              label="Show the flow as"
              items={VIEWS}
              selected={view}
              className={untitled ? undefined : "ml-auto max-sm:ml-0"}
            />
          )}
        </CardHeader>
      )}
      {empty ? (
        <CardBody>
          <EmptyState title="Nothing to show yet">
            The rule and the code path show here once PROTOLAB&apos;s run carries them.
          </EmptyState>
        </CardBody>
      ) : (
        <Lede lede={lede} />
      )}
      {hasCode ? (
        <TabPanel id={view} className="border-hairline rounded-none border-t">
          {view === "code" ? code(toRule) : rule()}
        </TabPanel>
      ) : (
        !empty && <div className="border-hairline border-t">{rule()}</div>
      )}
      {after}
    </>
  );
  return (
    <Card id={id} tabIndex={id ? -1 : undefined} className={CARD}>
      {hasCode ? (
        <Tabs
          selected={view}
          onSelect={(next) => {
            onView(next === "code" ? "code" : "rule");
          }}
        >
          {body}
        </Tabs>
      ) : (
        body
      )}
    </Card>
  );
}
