// The Waiting card's row while a contract that closed since the snapshot holds the close (ADR 0015
// §3): who runs PROTOLAB again, and which contract closed since.
import { andList } from "@/features/requests/question-words";
import { CircleDashed } from "@/ui/icons";
import { useContractView } from "../context";

export function HeldRow({ runner }: { runner: string }) {
  const { contract } = useContractView();
  const crs = [...new Set(contract.stale_baselines.map((b) => b.cr))];
  return (
    <li className="flex flex-wrap items-center gap-x-2 gap-y-0.5 py-2">
      <CircleDashed aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
      <span className="font-semibold">{runner || "The requester"}</span>{" "}
      <span className="text-ink-muted">
        runs PROTOLAB again · {andList(crs)} {crs.length === 1 ? "was" : "were"} approved since this
        request was simulated
      </span>
    </li>
  );
}
