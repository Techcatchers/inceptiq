// What the Timeline's rows read without passing it down (PRD 12 §6): the CR, the moment the tab
// rendered (so a running step's bars and relative times share one clock), and when the request's
// clock stopped (`totals.closed_at`): the closing stages from then on carry no time of their own.
import { createContext } from "react";

export const TimelineContext = createContext<{ cr: string; now: number; closedAt: string | null }>({
  cr: "",
  now: 0,
  closedAt: null,
});
