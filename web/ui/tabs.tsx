"use client";

// The CR tabs (DESIGN.md, CR tabs): a 3rem bar with a 2px accent underline on the selected tab, on
// HeroUI's Tabs (React Aria's: arrow keys, Home and End). Controlled, so the selected tab lives in the
// URL. The bar and the panel sit apart (the bar in the page's card band, the panel on the surface
// below), so they're separate parts inside one `Tabs`. On phones the bar scrolls sideways, with a fade
// at the edge that scrolls, and the selected tab scrolls into view in the bar, never the page.
import {
  Tab,
  TabIndicator,
  TabList,
  TabListContainer,
  TabPanel as HeroPanel,
  TabsRoot,
} from "@heroui/react";
import { useEffect, useRef, type ReactNode } from "react";
import { cn } from "./cn";
import { Check } from "./icons";
import { Skeleton } from "./skeleton";

export function Tabs({
  selected,
  onSelect,
  children,
}: {
  selected: string;
  onSelect: (id: string) => void;
  children: ReactNode;
}) {
  return (
    <TabsRoot
      selectedKey={selected}
      onSelectionChange={(key) => {
        onSelect(String(key));
      }}
      className="block"
    >
      {children}
    </TabsRoot>
  );
}

export interface TabItem {
  id: string;
  label: string;
  /** A count badge, e.g. what needs the person; `countLabel` says it in words. */
  count?: number;
  countLabel?: string;
  /** A quiet figure after the label ("3", "10 + 1 left out", "8/20"), in meta and ink-muted. */
  meta?: string;
  /** The meta figure in words, when the figure alone isn't ("–" is "not run"). */
  metaLabel?: string;
  /** The tab's whole name, when its words aren't it ("My requests, 18"). */
  name?: string;
  /** A count that changes (Requests' tabs): held at 2ch so the tabs don't move, and a 2ch skeleton
   * while `meta` is absent. */
  metaHold?: boolean;
}

export function TabBar({ label, items }: { label: string; items: TabItem[] }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const tab = ref.current?.querySelector<HTMLElement>('[aria-selected="true"]');
    // HeroUI's scroller (its ScrollShadow, which draws the edge fade) is the container's first child.
    const bar = ref.current?.querySelector('[data-slot="tabs-list-container"]')?.firstElementChild;
    if (!tab || !(bar instanceof HTMLElement)) return;
    // Scroll the bar, never the page (scrollIntoView would move the page too).
    const left = tab.offsetLeft - bar.clientWidth / 2 + tab.clientWidth / 2;
    bar.scrollLeft = Math.max(0, left);
  });
  return (
    <div ref={ref} className="-mx-4 sm:mx-0">
      <TabListContainer className="rounded-none bg-transparent [&>button]:hidden">
        <TabList
          aria-label={label}
          className="flex h-12 w-max gap-1 bg-transparent px-4 py-0 sm:px-0"
        >
          {items.map((item) => (
            <Tab
              key={item.id}
              id={item.id}
              aria-label={item.name}
              className={cn(
                "text-body text-ink-muted data-[selected=true]:text-ink relative h-12 w-auto shrink-0 gap-1.5 rounded-none px-3 font-medium whitespace-nowrap",
                // HeroUI dims a hovered tab to 0.7 opacity, which takes ink-muted under 4.5:1; hover
                // darkens it to ink instead.
                "hover:text-ink opacity-100 hover:opacity-100 data-[hovered=true]:opacity-100",
                "data-[hovered=true]:text-ink data-[focus-visible=true]:outline-accent outline-none data-[focus-visible=true]:outline-2 data-[focus-visible=true]:-outline-offset-2",
              )}
            >
              {item.label}
              {(Boolean(item.meta) || item.metaHold) && (
                <span
                  className={cn(
                    "text-meta text-ink-muted font-normal tabular-nums",
                    // 2ch of tabular figures, the skeleton too, so a tab keeps its width.
                    item.metaHold && "min-w-[2ch]",
                  )}
                >
                  {item.meta ? (
                    <>
                      <span aria-hidden={item.metaLabel ? true : undefined}>{item.meta}</span>
                      {item.metaLabel && <span className="sr-only">{item.metaLabel}</span>}
                    </>
                  ) : (
                    <Skeleton aria-hidden="true" className="inline-block h-3 w-[2ch] rounded-sm" />
                  )}
                </span>
              )}
              {item.count ? (
                <span className="text-tag bg-accent text-card inline-grid h-4.5 min-w-4.5 place-items-center rounded-full px-1 tabular-nums">
                  <span aria-hidden="true">{item.count}</span>
                  <span className="sr-only">{item.countLabel ?? String(item.count)}</span>
                </span>
              ) : null}
              <TabIndicator className="bg-accent absolute inset-x-0 top-auto bottom-0 h-0.5 rounded-none shadow-none" />
            </Tab>
          ))}
        </TabList>
      </TabListContainer>
    </div>
  );
}

/** A view switch inside a card ("Show the flow as": The rule | The code path): the toggle group's look
 * (DESIGN.md) on the tabs' semantics, so the arrow keys, Home and End move and select. The selected
 * tab has a check and a card fill, never colour alone. Under 40rem it spans the row at 2.5rem. */
export function SegmentedTabList({
  label,
  items,
  selected,
  className,
}: {
  label: string;
  items: readonly { id: string; label: string }[];
  selected: string;
  className?: string;
}) {
  return (
    <TabList
      aria-label={label}
      className={cn(
        "border-hairline bg-surface inline-flex h-auto w-fit min-w-0 flex-none gap-0.5 rounded-md border p-0.5 max-sm:grid max-sm:w-full max-sm:auto-cols-fr max-sm:grid-flow-col",
        className,
      )}
    >
      {items.map((item) => (
        <Tab
          key={item.id}
          id={item.id}
          className={cn(
            "text-body text-ink-muted h-8 w-auto gap-1 rounded-sm px-3 font-medium whitespace-nowrap opacity-100 max-sm:h-10",
            "data-[selected=true]:bg-card data-[selected=true]:text-ink data-[selected=true]:ring-border-strong data-[selected=true]:ring-1",
            "hover:text-ink hover:opacity-100 data-[hovered=true]:opacity-100",
            "data-[focus-visible=true]:outline-accent outline-none data-[focus-visible=true]:outline-2 data-[focus-visible=true]:outline-offset-2",
          )}
        >
          {/* Always drawn, so the switch keeps its width when the selection moves. */}
          <Check
            aria-hidden="true"
            className={cn("size-3.5", item.id !== selected && "invisible")}
          />
          {item.label}
        </Tab>
      ))}
    </TabList>
  );
}

export function TabPanel({
  id,
  children,
  className,
}: {
  id: string;
  children: ReactNode;
  className?: string;
}) {
  // Keyed by id: HeroUI's panel keeps the DOM id it first mounted with, so a page that renders
  // one panel for the selected tab left that tab's aria-controls naming no element after a switch
  // (axe aria-valid-attr-value, 20 Nov). Its children change with the tab anyway.
  return (
    <HeroPanel
      key={id}
      id={id}
      className={cn(
        // p-0: HeroUI's panel pads 0.5rem, which would set a page's cards inside its header's and tab
        // bar's left edge (DESIGN.md, principle 1).
        "data-[focus-visible=true]:outline-accent rounded-lg p-0 outline-none data-[focus-visible=true]:outline-2 data-[focus-visible=true]:outline-offset-4",
        className,
      )}
    >
      {children}
    </HeroPanel>
  );
}
