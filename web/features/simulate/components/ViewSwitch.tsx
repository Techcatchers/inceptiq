// Combined · Evaluation: the toggle group's look on the tabs'
// semantics (`ui/tabs` SegmentedTabList: arrow keys, Home and End), the first control in the section
// bar. Each tab's title says what the view is. Its panels are the views (SimulateResults).
import { SegmentedTabList } from "@/ui/tabs";

export type SimView = "combined" | "evaluation";

const VIEWS = [
  { id: "combined", label: "Combined" },
  { id: "evaluation", label: "Evaluation" },
] as const;

export const viewFrom = (param: string | null): SimView =>
  param === "evaluation" ? "evaluation" : "combined";

export function ViewSwitch({ view }: { view: SimView }) {
  return (
    <SegmentedTabList
      label="View"
      items={VIEWS}
      selected={view}
      className="shrink-0 max-sm:flex max-sm:w-fit"
    />
  );
}
