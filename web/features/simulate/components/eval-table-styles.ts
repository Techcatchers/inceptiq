// The Evaluation table's cell and header classes: a grid of blocks under 55rem (the explicit roles
// keep the table semantics), scoped to the table's own cells, never the edge-case mini tables.
export const EVAL_CELL =
  "border-hairline border-t px-3 py-3 align-top max-tablet:block max-tablet:border-t-0 max-tablet:px-0 max-tablet:py-2";
export const EVAL_HEAD =
  "bg-surface text-meta text-ink-muted px-3 py-2 text-left font-medium max-tablet:hidden";
export const EVAL_ROW =
  "max-tablet:border-hairline max-tablet:block max-tablet:border-t max-tablet:px-card-x";
