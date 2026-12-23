"use client";

// "What it touches" for a planning area (TouchList's twin, behind the same Show more): each line item
// the API walked to from the area's own, as Reader or Input, with its name, how it relates and its
// module. Names only, no cells. The walk returns up to 200, so the first 10 show, then ui/row-list-more
// adds 50 a press, focus on the first new row, "Showing 60 of 200" said once.
import { CardBody } from "@/ui/card";
import { ShowMoreRows, useShowMore } from "@/ui/row-list-more";
import { ShowMore } from "@/ui/show-more";
import type { ItemTouch } from "../impact-plan";

const SHOWN = 10;
const PAGE = 50;

export function PlanTouchList({
  id,
  label,
  touches,
}: {
  /** Unique on the page: Show more finds the first new row under it. */
  id: string;
  label: string;
  touches: ItemTouch[];
}) {
  const paging = useShowMore(touches.length, {
    initial: SHOWN,
    page: PAGE,
    focus: (i) => {
      document.querySelector<HTMLElement>(`#${id} [data-touch="${String(i)}"]`)?.focus();
    },
  });
  const rest = touches.length - paging.shown;
  return (
    <CardBody className="border-hairline border-t py-3">
      <ShowMore label={`What it touches · ${String(touches.length)}`}>
        <div id={id} className="grid">
          <ul aria-label={`What ${label} touches`} className="grid">
            {touches
              .slice(0, paging.shown)
              .map(({ ref, module, name, label: kind, verb, via }, i) => (
                <li
                  key={`${ref}-${via}`}
                  data-touch={i}
                  tabIndex={-1}
                  className="border-hairline focus-visible:outline-accent grid gap-x-4 gap-y-0.5 border-t py-2 outline-none first:border-t-0 focus-visible:outline-2 focus-visible:-outline-offset-2 sm:grid-cols-[5rem_minmax(0,1fr)]"
                >
                  <span className="text-ink-muted">{kind}</span>
                  <span className="grid min-w-0 gap-0.5">
                    <span translate="no" className="font-medium">
                      {name}
                    </span>
                    <span className="text-meta text-ink-muted">
                      {verb} <span translate="no">{via}</span> · in{" "}
                      <span translate="no">{module}</span>
                    </span>
                  </span>
                </li>
              ))}
          </ul>
          {paging.more && (
            <div className="border-hairline border-t pt-1">
              <ShowMoreRows
                onPress={paging.more}
                label={rest <= PAGE ? `Show ${String(rest)} more` : `Show ${String(PAGE)} more`}
              />
            </div>
          )}
          <p role="status" className="sr-only">
            {paging.status}
          </p>
        </div>
      </ShowMore>
    </CardBody>
  );
}
