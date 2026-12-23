// How much of a change in a planning model (SizeCard's ledger, in the model's card): code-counted
// facts only, from `PlanSystemOut.size`, on the same three tracks, so every figure shares one right
// edge. The risk factors a model has no measure for read Not measured: unmeasured, never failed and
// never 0. Until LOGIQ has read the line items it says when the counts come.
import { CardBody, CardFooter } from "@/ui/card";
import { Info } from "@/ui/icons";
import { planSizeLead, unmeasuredWords } from "../impact-plan";
import type { PlanSystem } from "../impact-plan-schemas";
import { InkWords } from "./InkWords";
import { ledgerRow } from "./SizeCard";

export function PlanLedger({ model }: { model: PlanSystem }) {
  const { size } = model;
  if (!size)
    return (
      <CardBody className="border-hairline border-t">
        <p className="text-meta text-ink-muted max-w-[62ch]">
          How much of a change is counted once LOGIQ has read the line items, so the numbers never
          shrink while you look.
        </p>
      </CardBody>
    );
  const modules = [...new Set(model.items.filter((i) => i.in_impact_set).map((i) => i.module))];
  return (
    <>
      <CardBody className="border-hairline border-t">
        <h3 className="font-medium">How much of a change</h3>
        <p className="max-w-[62ch] text-pretty">{planSizeLead(size)}</p>
      </CardBody>
      <dl>
        {ledgerRow(
          "Line items",
          size.line_items,
          size.line_items_unread > 0
            ? `LOGIQ expects these to change, and ${String(size.line_items_unread)} ${size.line_items_unread === 1 ? "is" : "are"} chosen but not read`
            : "LOGIQ expects these to change",
        )}
        {ledgerRow(
          "Modules",
          size.modules,
          modules.length === size.modules && <InkWords words={modules} and />,
        )}
        {ledgerRow(
          "Read by",
          size.readers,
          size.readers === 0 ? (
            "No line item outside them reads them"
          ) : (
            <>
              Line items in <InkWords words={size.reader_modules} and />
            </>
          ),
        )}
        {ledgerRow(
          "Downstream",
          size.downstream,
          "Line items that read them, directly or through others",
        )}
        {model.unmeasured.length > 0 &&
          ledgerRow(
            "Not measured",
            undefined,
            `${unmeasuredWords(model.unmeasured)}: a planning model has no measure for these yet. They're unmeasured, not failed.`,
          )}
      </dl>
      <CardFooter className="text-meta text-ink-muted flex-nowrap items-start justify-start gap-x-2">
        <Info aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
        <span className="min-w-0">
          Every count is from the model&apos;s formulas. No model estimates the size.
        </span>
      </CardFooter>
    </>
  );
}
