// Impact's file cards, for a request LOGIQ couldn't link (text only: the
// Linker's reply refused twice) and for snapshots from before the Linker: "Likely lands here" once
// LOGIQ has read them, or "Found in the index" by rank before it has; a card per file.
import { Info } from "@/ui/icons";
import { count, landsIn } from "../impact";
import type { Impact } from "../impact-schemas";
import { FileCard } from "./FileCard";

export function ImpactFiles({
  impact,
  crId,
  textOnly = false,
}: {
  impact: Impact;
  crId: string;
  textOnly?: boolean;
}) {
  const lands = landsIn(impact);
  const read = impact.reading === "done";
  return (
    <>
      {textOnly && (
        <p className="text-meta text-ink-muted flex items-center gap-1.5">
          <Info aria-hidden="true" className="size-3.5 shrink-0" />
          LOGIQ couldn&apos;t link your words to the code, so it searched with them as written.
        </p>
      )}
      {lands.length > 0 && (
        <h2 className="text-meta text-ink-muted font-normal">
          {read ? "Likely lands here" : "Found in the index"} · {count(lands.length, "file")}
          {!read && ", by rank"}
        </h2>
      )}
      {lands.map((file) => (
        <FileCard key={`${file.object}:${file.path}`} file={file} impact={impact} crId={crId} />
      ))}
    </>
  );
}
