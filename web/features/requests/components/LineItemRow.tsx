// One line item (DESIGN.md line item row, the function row's planning twin): a hairline-ruled row on
// the areas' grid, never a card in a card. "Module › Line item" with the module in ink-muted, LOGIQ's
// state mark in the state column, LOGIQ's note, the formula's start as code (else the notes' first
// line), then one meta line: its format and what it reads and what reads it, as the server counted.
// Only what the model map sends: never a list item or a cell.
import { StateMark } from "@/ui/state-mark";
import { ROW_GRID, STATE_CELL, TEXT_CELL } from "../area-grid";
import { itemLinks, itemState } from "../impact-plan";
import type { PlanItem } from "../impact-plan-schemas";
import type { Impact } from "../impact-schemas";

// Bound to the words either side, so a "·" never starts or ends a line (Core principle 7).
const DOT = " · ";

export function LineItemRow({
  item,
  index,
  reading,
}: {
  item: PlanItem;
  /** Its place in the area's list: Show more focuses the first new row by it. */
  index: number;
  reading: Impact["reading"];
}) {
  const { note } = item;
  return (
    <li
      data-item={index}
      tabIndex={-1}
      className={`border-hairline focus-visible:outline-accent border-t outline-none focus-visible:outline-2 focus-visible:-outline-offset-2 ${ROW_GRID}`}
    >
      <p translate="no" className={`text-pretty ${TEXT_CELL}`}>
        <span className="text-ink-muted">{item.module}</span>
        <span aria-hidden="true" className="text-ink-subtle">
          {" › "}
        </span>
        <span className="sr-only">, </span>
        <span className="font-semibold">{item.name}</span>
      </p>
      <StateMark kind={itemState(item, reading)} className={STATE_CELL} />
      {note && (
        <p className={`max-w-[62ch] text-pretty ${TEXT_CELL}`}>
          <span className="font-medium">LOGIQ:</span> {note.why}
        </p>
      )}
      {item.formula ? (
        <p className={`text-ink-muted flex min-w-0 items-baseline gap-x-2 ${TEXT_CELL}`}>
          Formula
          <code translate="no" className="text-mono text-ink min-w-0 font-mono wrap-anywhere">
            {item.formula}
          </code>
        </p>
      ) : (
        item.notes && (
          <p className={`text-ink-muted max-w-[62ch] text-pretty ${TEXT_CELL}`}>
            Notes: {item.notes}
          </p>
        )
      )}
      <p className={`text-meta text-ink-muted text-pretty ${TEXT_CELL}`}>
        <span translate="no" className="font-mono">
          {item.format}
        </span>
        {DOT}
        {itemLinks(item)}
      </p>
    </li>
  );
}
