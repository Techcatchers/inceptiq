// A time on Impact (DESIGN.md's Relative Time Rule): relative, the exact moment on hover, never broken.
import { formatExact, formatRelative } from "@/lib/dates";

export function When({ at }: { at: string }) {
  return (
    <time dateTime={at} title={formatExact(at)} className="whitespace-nowrap">
      {formatRelative(at)}
    </time>
  );
}
