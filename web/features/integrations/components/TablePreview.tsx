// One table's preview in the picker (approved database-connect design, admins only): opens in place
// under its row after a dashed hairline, never a dialog or a card. Its columns with their
// personal-data marks, then its 5 sample rows as read.
import { Info } from "@/ui/icons";
import type { Mark } from "../api";
import type { Column, TableDetail } from "../database-api";
import { markOf } from "../database-helpers";
import { ColumnsTable } from "./ColumnsTable";
import { SampleTable } from "./SampleTable";
import { Words } from "./Words";

interface Props {
  id: string;
  table: string;
  detail: TableDetail;
  marks: Mark[];
  onMark: (column: Column, sensitive: boolean) => void;
}

export function TablePreview({ id, table, detail, marks, onMark }: Props) {
  // A foreign key into a marked column is suggested too (ADR 0013 §7): say why it's marked.
  const followed = detail.columns.filter(
    (c) => c.references && c.suggested && markOf(marks, table, c),
  );
  return (
    <div id={id} className="border-hairline grid gap-4 border-t border-dashed pt-4 pb-2">
      <section className="grid gap-2">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h3 className="font-semibold">Columns</h3>
          <p className="text-meta text-ink-muted">
            A marked column&apos;s values never go to a model, and its codes aren&apos;t kept.
          </p>
        </div>
        <ColumnsTable table={table} detail={detail} marks={marks} onMark={onMark} />
        {followed.length > 0 && (
          <p className="text-meta text-ink-muted flex items-start gap-2">
            <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            <span>
              A column that refers to a marked column is suggested too:{" "}
              <Words
                words={followed.flatMap((c, i) => [...(i > 0 ? [", "] : []), { code: c.name }])}
              />{" "}
              here.
            </span>
          </p>
        )}
      </section>
      <section className="grid gap-2">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h3 className="font-semibold">Sample rows</h3>
          <p className="text-meta text-ink-muted">
            {detail.sample.length} {detail.sample.length === 1 ? "row" : "rows"} from the last read
            · admins only · never sent to a model
          </p>
        </div>
        <SampleTable table={table} detail={detail} marks={marks} />
      </section>
    </div>
  );
}
