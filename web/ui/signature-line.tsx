// Who signs a contract version (ADR 0014 §4): one item per
// signer, pinned to the version's fingerprint. A department reads "Finance signed by Tomás Ferreira
// 14:52" ("signed by Kenji Watanabe (assigned)" for an assignee) or "Finance waiting"; a person the requester mentioned reads "Lena Brandt (mentioned)
// waiting", or "left the project" once they're no longer in it. Signed is CircleCheck in success
// with the time; waiting is CircleDashed; left is CircleMinus. Words carry every state, never colour
// alone. An optional note line (RotateCcw) says when signatures reset. A signer brought in by an earlier
// contract (ADR 0015 §5) carries why on a meta line under its name, on a line of its own.
import { cn } from "./cn";
import { CircleCheck, CircleDashed, CircleMinus, RotateCcw } from "./icons";

export interface Signer {
  /** Unique in the list: the department's or the person's ID. */
  key: string;
  /** The department's name, or the person's. */
  label: string;
  kind: "department" | "person";
  state: "signed" | "waiting" | "lapsed";
  /** Who signed, once signed. */
  name?: string;
  /** A department's signature by an assignee of one of its questions, not a sign-off person. */
  assigned?: boolean;
  /** The time it was signed, shown as is ("14:52"). */
  at?: string;
  /** The full date and time for `<time dateTime>`. */
  iso?: string;
  /** Why they sign, when an earlier contract brought them in (the API's `Signer.reason`): "Signed
   * CR-1042's contract v2, which changes on I-03 and I-04". */
  why?: string;
}

const ICONS = {
  signed: { icon: CircleCheck, className: "text-success" },
  waiting: { icon: CircleDashed, className: "text-ink-muted" },
  lapsed: { icon: CircleMinus, className: "text-ink-muted" },
};

function stateWords(s: Signer) {
  if (s.state === "lapsed") return "left the project";
  if (s.state === "waiting") return "waiting";
  if (s.kind === "person" || !s.name) return "signed";
  return `signed by ${s.name}${s.assigned ? " (assigned)" : ""}`;
}

export function SignatureLine({
  label,
  signers,
  note,
}: {
  /** The list's accessible name: "Signatures, pinned to 4be07d2". */
  label: string;
  signers: Signer[];
  note?: string;
}) {
  return (
    <ul aria-label={label} className="flex flex-wrap gap-x-4 gap-y-1">
      {signers.map((s) => {
        const { icon: Icon, className } = ICONS[s.state];
        return (
          <li
            key={s.key}
            className={cn("inline-flex flex-wrap items-center gap-x-1.5", s.why && "basis-full")}
          >
            <Icon aria-hidden="true" className={cn("size-4 shrink-0", className)} />
            <span className="font-semibold">{s.label}</span>{" "}
            {s.kind === "person" && <span className="text-ink-muted">(mentioned) </span>}
            <span className="text-ink-muted">{stateWords(s)}</span>{" "}
            {s.state === "signed" && s.at && (
              <time dateTime={s.iso} className="text-ink-muted tabular-nums">
                {s.at}
              </time>
            )}
            {s.why && <span className="text-meta text-ink-muted basis-full pl-5.5">{s.why}</span>}
          </li>
        );
      })}
      {note && (
        <li className="text-ink-muted inline-flex basis-full items-center gap-1.5">
          <RotateCcw aria-hidden="true" className="size-4 shrink-0" />
          {note}
        </li>
      )}
    </ul>
  );
}
