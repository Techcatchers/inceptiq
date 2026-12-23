// An area's disclosure (DESIGN.md Impact areas): a ghost button on the rows' text edge, "Show the code"
// or "Hide the code", then where it is in meta ("· 2 functions in lyrics.py"), the area's label in
// screen-reader text. It expands in place, revealing the area's code: not a picker. A planning area's
// reads "Show the line items · 4 line items in Pricing" (`what` and `summary`).
import { Button } from "@/ui/button";
import { ChevronDown } from "@/ui/icons";
import { cn } from "@/ui/cn";
import { splitPath } from "../helpers";
import { count, type AreaFile } from "../impact";

/** "2 functions" in "lyrics.py", or in "2 files". */
function codeSummary(files: AreaFile[]): { what: string; where: string } {
  const [one] = files;
  return {
    what: count(files.flatMap((f) => f.symbols).length, "function"),
    where: files.length === 1 && one ? splitPath(one.file.path).base : count(files.length, "file"),
  };
}

export function ShowTheCode({
  label,
  files,
  what = "the code",
  summary,
  controls,
  open,
  onToggle,
}: {
  label: string;
  /** A code area's files; a planning area passes its own `summary` instead. */
  files?: AreaFile[];
  what?: "the code" | "the line items";
  summary?: { what: string; where: string };
  /** The id of the code it shows. */
  controls: string;
  open: boolean;
  onToggle: () => void;
}) {
  const { what: counted, where } = summary ?? codeSummary(files ?? []);
  return (
    // -ml-2: the ghost's padding, so its chevron sits on the rows' text edge.
    <Button
      variant="ghost"
      aria-expanded={open}
      aria-controls={controls}
      onPress={onToggle}
      className="text-ink -ml-2 h-9 max-w-[calc(100%+0.5rem)] min-w-0 justify-start"
    >
      <ChevronDown
        aria-hidden="true"
        className={cn(
          "text-ink-muted shrink-0 transition-transform duration-150 motion-reduce:transition-none",
          open && "rotate-180",
        )}
      />
      <span className="whitespace-nowrap">
        {open ? "Hide" : "Show"} {what} <span className="sr-only">for {label}</span>
      </span>{" "}
      {/* The space above is for the accessible name: whitespace between flex items isn't drawn. */}
      <span className="text-meta text-ink-muted min-w-0 truncate font-normal">
        · {counted} in <span translate="no">{where}</span>
      </span>
    </Button>
  );
}
