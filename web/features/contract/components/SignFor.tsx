// Who a signature counts for (ADR 0014 §4): when the signer may sign for more than one department, a
// native checkbox group, all checked to start, so they can leave one for a colleague; for one
// department, nothing to choose. "You also sign personally" when the requester mentioned them, since
// one press counts for both. Read-only while the signature is held.
import { cn } from "@/ui/cn";
import { AtSign, Building2 } from "@/ui/icons";
import type { SignAs } from "../schemas";

interface Props {
  can: SignAs;
  /** The department IDs left unticked. */
  skipped: ReadonlySet<string>;
  onToggle: (id: string, on: boolean) => void;
  isReadOnly: boolean;
}

const SIGN_FOR_HINT = "sign-for-hint";

export function SignFor({ can, skipped, onToggle, isReadOnly }: Props) {
  const several = can.departments.length > 1;
  return (
    <>
      {several && (
        <fieldset className="grid gap-2" aria-describedby={SIGN_FOR_HINT}>
          <legend className="font-semibold">Sign for</legend>
          <p id={SIGN_FOR_HINT} className="text-meta text-ink-muted">
            You may sign for each of these. One signature counts for the department.
          </p>
          <ul className="grid gap-2">
            {can.departments.map((d) => {
              const on = !skipped.has(d.id);
              return (
                <li key={d.id}>
                  <label
                    className={cn(
                      "flex min-h-11 cursor-pointer items-center gap-3 rounded-md border px-4 py-2 font-medium",
                      on ? "border-accent bg-accent-tint" : "border-hairline bg-card",
                      isReadOnly && "cursor-default",
                    )}
                  >
                    <input
                      type="checkbox"
                      checked={on}
                      disabled={isReadOnly}
                      onChange={(event) => {
                        onToggle(d.id, event.target.checked);
                      }}
                      className="accent-accent size-4 shrink-0"
                    />
                    <Building2 aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
                    {d.name}
                  </label>
                </li>
              );
            })}
          </ul>
        </fieldset>
      )}
      {can.as_person && (
        <p className="flex items-start gap-2">
          <AtSign aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
          <span>
            {can.departments.length > 0 ? (
              <>
                <strong className="font-semibold">You also sign personally:</strong> you were
                mentioned in this request, so one press counts for you as well.
              </>
            ) : (
              <>
                <strong className="font-semibold">You sign personally:</strong> you were mentioned
                in this request.
              </>
            )}
          </span>
        </p>
      )}
    </>
  );
}
