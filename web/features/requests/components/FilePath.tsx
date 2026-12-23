// A path under DESIGN.md's Full Text Rule: the directory truncates first, the file name stays whole,
// and the full path is in the title. Mono, because it's code.
import { cn } from "@/ui/cn";
import { splitPath } from "../helpers";

export function FilePath({ path, className }: { path: string; className?: string }) {
  const { dir, base } = splitPath(path);
  return (
    <span title={path} translate="no" className={cn("text-mono flex min-w-0 font-mono", className)}>
      {dir && <span className="text-ink-muted min-w-0 truncate">{dir}</span>}
      <span className="shrink-0 font-semibold">{base}</span>
    </span>
  );
}
