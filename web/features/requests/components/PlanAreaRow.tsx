"use client";

// One area in a planning model's card (DESIGN.md area row, with line items for functions): an li on
// the shared grid, its label an h3, the server's rolled-up state in the state column, one line under
// the label, then Show the line items, which opens the area's line items under the row: the first 5,
// then ui/row-list-more (one press shows the rest, focus moves to the first new row, "Showing 9 of 9"
// is said once), then What it touches. Open hides the line, as the code's area row does.
// The row for line items outside every area has no state of its own.
import { useState } from "react";
import { ShowMoreRows, useShowMore } from "@/ui/row-list-more";
import { StateMark, type StateKind } from "@/ui/state-mark";
import { ROW_GRID, STATE_CELL, TEXT_CELL } from "../area-grid";
import { itemsWhere, itemTouches } from "../impact-plan";
import type { PlanItem, PlanSystem } from "../impact-plan-schemas";
import type { Impact } from "../impact-schemas";
import { LineItemRow } from "./LineItemRow";
import { PlanTouchList } from "./PlanTouchList";
import { ShowTheCode } from "./ShowTheCode";

/** Line items shown before Show more. */
const SHOWN = 5;

export function PlanAreaRow({
  id,
  label,
  note,
  mark,
  items,
  model,
  reading,
}: {
  /** Unique on the page: the line items' id hangs off it. */
  id: string;
  label: string;
  note: string;
  /** Null for the row of line items outside the areas. */
  mark: StateKind | null;
  items: PlanItem[];
  model: PlanSystem;
  reading: Impact["reading"];
}) {
  const [open, setOpen] = useState(false);
  const shown = `${id}-items`;
  const touches = itemTouches(model, items);
  const paging = useShowMore(items.length, {
    initial: SHOWN,
    page: items.length,
    focus: (i) => {
      document.querySelector<HTMLElement>(`#${shown} [data-item="${String(i)}"]`)?.focus();
    },
  });
  return (
    <li data-area={id} className="border-hairline border-t">
      <div className={ROW_GRID}>
        <h3 className={`font-medium text-balance ${TEXT_CELL}`}>{label}</h3>
        {mark && <StateMark kind={mark} className={STATE_CELL} />}
        {!open && <p className={`text-ink-muted max-w-[62ch] text-pretty ${TEXT_CELL}`}>{note}</p>}
        <div className={TEXT_CELL}>
          <ShowTheCode
            label={label}
            what="the line items"
            summary={itemsWhere(items)}
            controls={shown}
            open={open}
            onToggle={() => {
              setOpen(!open);
            }}
          />
        </div>
      </div>
      <div id={shown} hidden={!open} className="border-hairline border-t">
        <ul aria-label={`Line items for ${label}`}>
          {items.slice(0, paging.shown).map((item, i) => (
            <LineItemRow key={item.ref} index={i} item={item} reading={reading} />
          ))}
        </ul>
        {paging.more && (
          <div className="border-hairline px-card-x border-t py-1">
            <ShowMoreRows
              onPress={paging.more}
              label={`Show ${String(items.length - paging.shown)} more`}
            />
          </div>
        )}
        <p role="status" className="sr-only">
          {paging.status}
        </p>
        {touches.length > 0 && (
          <PlanTouchList id={`${id}-touches`} label={label} touches={touches} />
        )}
      </div>
    </li>
  );
}
