// A planning model on Impact (ADR 0016 §7, as amended; the areas card's design, option A, with a
// model in place of a repo and line items in place of functions): one card per model the exploration
// chose. The header names the model, then "Planning model · version from 6 days ago · read by LOGIQ 2
// hours ago". The body is one code-written line summing the rows (or, while LOGIQ reads, what it's
// doing); then an area row per area with a line item here, in the Linker's order, and one for line
// items found outside the areas; then How much of a change from the server's counts, and the risk
// factors a model has no measure for, as not measured. Nothing here is a model's estimate.
import type { ReactNode } from "react";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { count, MARK, rollupLine, type ImpactView } from "../impact";
import { isTime } from "@/lib/dates";
import { modelAreaNote, modelAreas, outsideAreas } from "../impact-plan";
import type { PlanSystem } from "../impact-plan-schemas";
import type { Impact } from "../impact-schemas";
import { PlanAreaRow } from "./PlanAreaRow";
import { PlanLedger } from "./PlanLedger";
import { When } from "./When";

const version = (v: string) =>
  isTime(v) ? (
    <>
      version from <When at={v} />
    </>
  ) : (
    <>
      version{" "}
      <code translate="no" className="font-mono">
        {v}
      </code>
    </>
  );

/** "Planning model · version from 6 days ago, synced since · read by LOGIQ 2 hours ago". */
function meta(model: PlanSystem, view: ImpactView, impact: Impact): ReactNode {
  const done = view !== "reading" && !MARK[view] && impact.at;
  return (
    <span className="text-meta text-ink-muted">
      Planning model
      {model.version && <> · {version(model.version)}</>}
      {model.state === "stale" && ", synced since"}
      {view === "reading" ? (
        " · linked by LOGIQ, now reading"
      ) : done ? (
        <>
          {" · "}read by LOGIQ <When at={done} />
        </>
      ) : null}
      {model.rereading && " · reading again"}
    </span>
  );
}

const waiting = (view: ImpactView) => view === "syncing" || view === "linking";

/** The card's one line: waiting for the link, reading, then the rollup; none once a run stopped. */
function line(view: ImpactView, impact: Impact, model: PlanSystem): string | null {
  const areas = modelAreas(model, impact).length;
  if (waiting(view)) return "Areas show once LOGIQ has linked your words to the models again.";
  if (model.state === "removed")
    return "The model no longer holds the line items LOGIQ chose. Explore again to read it as it is now.";
  if (view === "reading")
    return `LOGIQ linked your request to ${count(areas, "area")} in this model and is reading the line items behind them.`;
  if (MARK[view]) return null;
  return rollupLine(modelAreas(model, impact).map((a) => a.area));
}

export function PlanCard({
  model,
  index,
  impact,
  view,
  live,
}: {
  model: PlanSystem;
  /** Its place among the models: the rows' ids hang off it. */
  index: number;
  impact: Impact;
  view: ImpactView;
  /** The tab's one live region (the first model's line, when no code card holds it). */
  live: boolean;
}) {
  const areas = modelAreas(model, impact);
  const outside = outsideAreas(model);
  const lead = line(view, impact, model);
  const mark = MARK[view];
  const id = `model-${String(index)}`;
  return (
    <Card className="@container">
      <CardHeader>
        <CardTitle className="flex-[1_1_12rem]">
          <span translate="no">{model.label}</span>
        </CardTitle>
        {meta(model, view, impact)}
      </CardHeader>
      {lead !== null && (
        <CardBody>
          <p aria-live={live ? "polite" : undefined} className="max-w-[62ch] text-pretty">
            {lead}
          </p>
        </CardBody>
      )}
      {model.items.length > 0 && !waiting(view) && (
        <ul aria-label={`Areas in ${model.label}`}>
          {areas.map((a, i) => (
            <PlanAreaRow
              key={a.area.n}
              id={`${id}-area-${String(i)}`}
              label={a.area.label}
              note={mark ? a.area.why : modelAreaNote(a)}
              mark={mark ?? a.area.state}
              items={a.items}
              model={model}
              reading={impact.reading}
            />
          ))}
          {outside.length > 0 && (
            <PlanAreaRow
              id={`${id}-outside`}
              label="Outside the areas"
              note="Your words, or their meaning, found these too."
              mark={null}
              items={outside}
              model={model}
              reading={impact.reading}
            />
          )}
        </ul>
      )}
      {model.items.length > 0 && !waiting(view) && <PlanLedger model={model} />}
    </Card>
  );
}
