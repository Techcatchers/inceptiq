// The approvals the owner's stated answers wait for (ADR 0010 §3, §6): "Priya Shah (Finance) to approve
// your answer to D1 · since 17:41", each with a reminder. The time never wraps away from "since".
import { formatWhen } from "@/lib/dates";
import { CircleDashed } from "@/ui/icons";
import { names } from "../helpers";
import type { Asked } from "../schemas";
import { RemindButton } from "./RemindButton";

export function WaitApprovals({
  approvals,
  remind,
}: {
  approvals: Asked[];
  remind: { pending: boolean; send: (questionIds: string[]) => void };
}) {
  if (approvals.length === 0) return null;
  return (
    <section className="grid gap-2 pt-3">
      <p className="text-meta font-semibold">Approvals</p>
      {approvals.map((a) => (
        <div key={a.question_id} className="flex flex-wrap items-start gap-x-3 gap-y-1">
          <CircleDashed aria-hidden="true" className="text-ink-muted mt-1 size-4 shrink-0" />
          <p className="min-w-0 flex-1 basis-56">
            <span className="font-semibold">{names(a.asked)}</span>
            {a.department && ` (${a.department.name})`} to approve your answer to{" "}
            <span className="font-mono">{a.label}</span>
            {a.asked_at && (
              <span className="whitespace-nowrap"> · since {formatWhen(a.asked_at)}</span>
            )}
          </p>
          <RemindButton
            name={a.asked[0]?.display_name ?? ""}
            pending={remind.pending}
            onPress={() => {
              remind.send([a.question_id]);
            }}
          />
        </div>
      ))}
    </section>
  );
}
