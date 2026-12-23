// The CR approved by the requester alone (ADR 0014 §4): no department was involved and nobody was
// tagged, so their approval closed it at once. Never silent: the line says so, at the risk level
// frozen at build, with each fired risk floor whose area matched no department in the project. The CR
// page and the Contract page both show it; a null level (the CR not read yet) leaves the level out.
import { CircleCheck } from "@/ui/icons";
import { floorName } from "../helpers";
import type { Cr } from "../schemas";

type Alone = NonNullable<Cr["approved_alone"]>;

export function ApprovedAlone({
  alone,
}: {
  alone: Omit<Alone, "level"> & { level: string | null };
}) {
  return (
    <div className="text-meta text-ink-muted grid gap-1">
      <p className="flex items-center gap-1.5">
        <CircleCheck aria-hidden="true" className="text-success size-3.5 shrink-0" />
        <span>
          Approved by the requester alone{alone.level ? ` at ${alone.level} risk` : ""}: no
          department was involved
        </span>
      </p>
      {alone.unmatched_floors.length > 0 && (
        <ul className="grid gap-0.5 pl-5">
          {alone.unmatched_floors.map((f) => (
            <li key={f.floor}>
              {floorName(f.floor)}{" "}
              {f.verdict === "none"
                ? "matched no department in this project"
                : "matched more than one department in this project"}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
