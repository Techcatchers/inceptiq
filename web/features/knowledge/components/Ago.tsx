// A relative time with its exact moment on hover (DESIGN.md, the Relative Time Rule): "2 days ago".
// It never breaks inside.
import { formatExact, formatRelative } from "@/lib/dates";

export function Ago({ at, prefix }: { at: string; prefix?: string }) {
  return (
    <time dateTime={at} title={formatExact(at)} className="whitespace-nowrap">
      {prefix && `${prefix} `}
      {formatRelative(at)}
    </time>
  );
}
