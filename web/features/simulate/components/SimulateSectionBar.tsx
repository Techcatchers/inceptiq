"use client";

// The section bar: the view switch, a hairline divider, then the
// current view's sections as real in-page links (#s-systems), so Back, middle-click and Copy link
// work. Sticky at the top on a surface backing at every width; under ~62rem the whole bar scrolls
// sideways and the current link scrolls into view in it, never the page. A jump moves focus to the section's
// heading. The current section is the last whose top passed 130px from the viewport's top (at the
// page's end, the last link): one scroll listener on requestAnimationFrame, no observer library.
import { useEffect, useRef, useState, type MouseEvent } from "react";
import { cn } from "@/ui/cn";
import type { IndexLink } from "../two-runs";
import { ViewSwitch, type SimView } from "./ViewSwitch";

const PASSED = 130;

/** The link whose section's top is the last to pass the line, or the last one at the page's end. */
function current(links: IndexLink[]): string | undefined {
  const end = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
  if (end) return links.at(-1)?.id;
  let at = links[0]?.id;
  for (const l of links) {
    const el = document.getElementById(l.id);
    if (el && el.getBoundingClientRect().top <= PASSED) at = l.id;
  }
  return at;
}

function useCurrent(links: IndexLink[]): string | undefined {
  const [at, setAt] = useState<string | undefined>(links[0]?.id);
  const key = links.map((l) => l.id).join(" ");
  useEffect(() => {
    let frame = 0;
    const read = () => {
      frame = 0;
      setAt(current(links));
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(read);
    };
    read();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      if (frame) cancelAnimationFrame(frame);
    };
    // The links are rebuilt each render; their ids are what matter.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return at;
}

/** Scroll the section's heading to just under the bar, focus it, and record the hash. */
function jump(e: MouseEvent<HTMLAnchorElement>, id: string) {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
  const el = document.getElementById(id);
  if (!el) return;
  e.preventDefault();
  window.history.pushState(window.history.state, "", `#${id}`);
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  el.scrollIntoView({ block: "start", behavior: still ? "instant" : "smooth" });
  el.focus({ preventScroll: true });
}

export function SimulateSectionBar({ view, links }: { view: SimView; links: IndexLink[] }) {
  const at = useCurrent(links);
  const bar = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const list = bar.current;
    const link = list?.querySelector<HTMLElement>('[aria-current="true"]');
    if (!list || !link) return;
    // Scroll the bar, never the page (scrollIntoView would move the page too).
    const box = list.getBoundingClientRect();
    const at = link.getBoundingClientRect();
    const left = list.scrollLeft + at.left - box.left - box.width / 2 + at.width / 2;
    list.scrollLeft = Math.max(0, left);
  }, [at]);
  return (
    <div className="bg-canvas sticky top-0 z-20 -mx-4 px-4 py-2 sm:mx-0 sm:px-0">
      {/* One scroller for the switch and the links, so a phone scrolls the whole bar. */}
      <div
        ref={bar}
        className="bg-card shadow-raised flex min-w-0 [scrollbar-width:none] items-center gap-1 overflow-x-auto rounded-lg p-1 [&::-webkit-scrollbar]:hidden"
      >
        <ViewSwitch view={view} />
        <span aria-hidden="true" className="bg-hairline mx-1 h-6 w-px shrink-0" />
        <nav aria-label="Sections on this view" className="shrink-0">
          <ol className="flex gap-0.5">
            {links.map((l) => {
              const here = l.id === at;
              return (
                <li key={l.id} className="shrink-0">
                  <a
                    href={`#${l.id}`}
                    aria-current={here ? "true" : undefined}
                    onClick={(e) => {
                      jump(e, l.id);
                    }}
                    className={cn(
                      "text-ink-muted hover:bg-surface-muted inline-flex h-8 items-center gap-1.5 rounded-sm px-2.5 font-medium whitespace-nowrap",
                      "focus-visible:outline-accent outline-none focus-visible:outline-2 focus-visible:-outline-offset-2",
                      here &&
                        "bg-surface-muted text-ink shadow-[inset_0_-0.125rem_0_var(--color-ink)]",
                    )}
                  >
                    {l.label}
                    {l.count !== undefined && (
                      <span className="text-ink-subtle tabular-nums">{l.count}</span>
                    )}
                  </a>
                </li>
              );
            })}
          </ol>
        </nav>
      </div>
    </div>
  );
}
