// The shared grid of Impact's rows (DESIGN.md Impact areas, Core principle 1): area rows, function rows
// and word hits all put the state mark in one fixed 7.5rem column, 1rem from the text, so it starts at
// one x down the tab. Under a 30rem card it drops under the label onto the text edge, still one x.
export const ROW_GRID =
  "px-card-x grid grid-cols-[minmax(0,1fr)_7.5rem] items-start gap-x-4 gap-y-1 py-3 @max-[30rem]:grid-cols-1";

/** The state column: row 1, column 2; under a 30rem card, row 2 on the text edge. */
export const STATE_CELL =
  "col-start-2 row-start-1 @max-[30rem]:col-start-1 @max-[30rem]:row-start-2";

/** Everything else in a row: the text column, in order. */
export const TEXT_CELL = "col-start-1 min-w-0";

/** "Changes what CR-1042 signed" (OverlapCard): the text, then a fixed 11rem column for what runs
 * there, 1rem apart; one column under a 34rem card, with the column the row's last line. */
export const OVERLAP_ROW =
  "px-card-x grid grid-cols-[minmax(0,1fr)_11rem] items-start gap-x-4 gap-y-1 py-3 @max-[34rem]:grid-cols-1";
export const OVERLAP_CELL =
  "col-start-2 row-span-2 row-start-1 @max-[34rem]:col-start-1 @max-[34rem]:row-span-1 @max-[34rem]:row-start-auto";
