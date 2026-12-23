// Planning areas with no line item to show (ADR 0016 §7): the Linker named them in a planning model
// that wasn't among those chosen, or that no longer holds the line items it chose, so nothing behind
// them was read. It shows on a code request too, with no model's card beside it. One card after the
// models', on the areas' grid: each area's label, its state mark (the server's, Not read) and the
// Linker's why. No disclosure, since there's nothing to open. No card when there are none.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { StateMark } from "@/ui/state-mark";
import { ROW_GRID, STATE_CELL, TEXT_CELL } from "../area-grid";
import { count } from "../impact";
import { unplacedAreas } from "../impact-plan";
import type { Impact } from "../impact-schemas";

export function UnplacedAreasCard({ impact }: { impact: Impact }) {
  const areas = unplacedAreas(impact);
  if (areas.length === 0) return null;
  return (
    <Card className="@container">
      <CardHeader>
        <CardTitle className="flex-[1_1_12rem]">Linked, with no line item chosen</CardTitle>
        <span className="text-meta text-ink-muted">{count(areas.length, "area")}</span>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch] text-pretty">
          LOGIQ linked {areas.length === 1 ? "this area" : "these areas"} to a planning model, but
          no line item behind {areas.length === 1 ? "it" : "them"} was read: the model wasn&apos;t
          among those chosen, or no longer holds them.
        </p>
      </CardBody>
      <ul aria-label="Areas with no line item chosen">
        {areas.map((area) => (
          <li key={area.n} className={`border-hairline border-t ${ROW_GRID}`}>
            <h3 className={`font-medium text-balance ${TEXT_CELL}`}>{area.label}</h3>
            <StateMark kind={area.state} className={STATE_CELL} />
            <p className={`text-ink-muted max-w-[62ch] text-pretty ${TEXT_CELL}`}>{area.why}</p>
          </li>
        ))}
      </ul>
    </Card>
  );
}
