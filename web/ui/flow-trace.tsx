"use client";

// Trace one scenario (DESIGN.md, How the change flows): a ghost disclosure on the card's text edge,
// closed by default, for checking the figures. Open, a surface body (the card's bottom radius): a
// labelled native select of scenarios, then Today and After (5fr 7fr from a 44rem card, stacked
// below), each an ordered list of the code's steps (label, value at 500, right-aligned and tabular,
// at most 30rem wide) and the outputs above a hairline. It doesn't step, move or scroll; the lists sit
// in a polite live region, so a new scenario is announced. Values are the API's display strings.
import { Button } from "./button";
import { cn } from "./cn";
import { ChevronDown } from "./icons";
import { Select } from "./select";

export interface TraceData {
  system_id: string;
  today: { step: number; label: string; value: string }[];
  after: { step: number; label: string; value: string }[];
  outputs: { name: string; today: string; after: string }[];
}

const sentence = (s: string) => {
  const t = s.replaceAll("_", " ").trim();
  return t.charAt(0).toUpperCase() + t.slice(1);
};

const ROW = "grid max-w-[30rem] grid-cols-[1.5rem_minmax(0,1fr)_auto] items-baseline gap-x-2";

function Half({
  title,
  trace,
  half,
}: {
  title: string;
  trace: TraceData;
  half: "today" | "after";
}) {
  const steps = trace[half];
  return (
    <section className="min-w-0">
      <h3 className="text-meta text-ink-muted mb-2 font-medium">{title}</h3>
      {steps.length > 0 && (
        <ol className="grid gap-1">
          {steps.map((s, i) => (
            <li key={`${String(s.step)}:${String(i)}`} className={ROW}>
              <span
                aria-hidden="true"
                className="text-meta text-ink-subtle text-right tabular-nums"
              >
                {i + 1}
              </span>
              <span>{sentence(s.label)}</span>
              <span className="text-right font-medium tabular-nums">{s.value}</span>
            </li>
          ))}
        </ol>
      )}
      <dl
        className={cn(
          "grid max-w-[30rem] gap-1",
          steps.length > 0 && "border-hairline mt-3 border-t pt-3",
        )}
      >
        {trace.outputs.map((o) => (
          <div key={o.name} className={ROW}>
            <dt className="col-start-2 font-medium">{sentence(o.name)}</dt>
            <dd className="text-right font-medium tabular-nums">{o[half]}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** Each system's trace of the chosen scenario, in a polite live region; one that didn't run says so. */
function Traces({
  systems,
  traces,
}: {
  systems: { id: string; label: string }[];
  traces: TraceData[];
}) {
  const named = systems.length > 1;
  return (
    <div aria-live="polite" className="divide-hairline grid divide-y">
      {systems.map((sys) => {
        const trace = traces.find((t) => t.system_id === sys.id);
        return (
          <div key={sys.id} className="px-card-x grid gap-3 py-4">
            {named && <h3 className="font-semibold">{sys.label}</h3>}
            {trace ? (
              <div className="grid gap-4 @min-[44rem]:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] @min-[44rem]:gap-6">
                <Half title="Today" trace={trace} half="today" />
                <Half title="After the change" trace={trace} half="after" />
              </div>
            ) : (
              <p className="text-ink-muted">
                This scenario didn&apos;t run for {sys.label}, so there&apos;s no trace.
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function TraceScenario({
  id,
  open,
  onToggle,
  scenarios,
  value,
  onPick,
  systems,
  traces,
  source,
}: {
  /** The body's id, for the button's aria-controls. */
  id: string;
  open: boolean;
  onToggle: (open: boolean) => void;
  /** "S6 · Top Hindi result has no lyrics for a user in India". */
  scenarios: { id: string; label: string }[];
  value: string;
  onPick: (scenario: string) => void;
  /** The systems traced, each under its name when there are several. */
  systems: { id: string; label: string }[];
  /** The chosen scenario's traces. */
  traces: TraceData[];
  /** "run 1's trace". */
  source: string;
}) {
  return (
    <div>
      <div className="px-card-x border-hairline flex flex-wrap items-center gap-x-3 gap-y-2 border-t py-3">
        <Button
          variant="ghost"
          className="-ml-2"
          aria-expanded={open}
          aria-controls={id}
          onPress={() => {
            onToggle(!open);
          }}
        >
          <ChevronDown
            aria-hidden="true"
            className={cn(
              "transition-transform duration-150 ease-out motion-reduce:transition-none",
              open && "rotate-180",
            )}
          />
          Trace one scenario
        </Button>
        <span className="text-meta text-ink-muted">
          For checking the figures: the value each step of the code took for one record, today and
          after.
        </span>
      </div>
      <div id={id} hidden={!open} className="bg-surface border-hairline rounded-b-lg border-t">
        {open && (
          <>
            <div className="px-card-x flex flex-wrap items-center gap-x-3 gap-y-2 pt-3">
              <label htmlFor={`${id}-pick`} className="text-meta text-ink-muted font-medium">
                Scenario
              </label>
              <Select
                id={`${id}-pick`}
                value={value}
                className="max-w-[30rem] flex-[0_1_30rem] max-sm:flex-[1_1_100%]"
                onChange={(e) => {
                  onPick(e.target.value);
                }}
              >
                {scenarios.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </Select>
            </div>
            <Traces systems={systems} traces={traces} />
            <p className="text-meta text-ink-muted px-card-x pb-4">
              Every value is from running the code in the sandbox: {source}.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
