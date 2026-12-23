// A stored call output whose shape the dialog doesn't read on its own (LOGIQ's exploration notes,
// the Linker's systems), as a plain outline: each key in words with its value, lists as lists, and
// a multi-line string as code. Never a raw JSON dump; past six levels it's one line of text.
import type { ReactNode } from "react";

const DEPTH = 6;

const words = (key: string) => {
  const spaced = key.replaceAll("_", " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
};

function scalar(value: unknown): ReactNode {
  if (value === null || value === undefined) return "–";
  if (typeof value === "string" && value.includes("\n"))
    return (
      <pre className="bg-surface text-mono overflow-x-auto rounded-md px-3 py-2 font-mono whitespace-pre-wrap">
        {value}
      </pre>
    );
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return typeof value === "string" || typeof value === "number"
    ? String(value)
    : JSON.stringify(value);
}

/** The value as an outline, `depth` levels in. */
export function outline(value: unknown, depth = 0): ReactNode {
  if (depth >= DEPTH || value === null || typeof value !== "object") return scalar(value);
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-ink-muted">None</span>;
    return (
      <ul className="grid gap-1.5">
        {value.map((item, i) => (
          // Stored in order; items may repeat, so the index is the key.
          <li key={i} className="border-hairline border-l pl-3">
            {outline(item, depth + 1)}
          </li>
        ))}
      </ul>
    );
  }
  return (
    <dl className="grid gap-1">
      {Object.entries(value).map(([key, item]) => (
        <div key={key} className="grid gap-0.5">
          <dt className="text-meta text-ink-muted">{words(key)}</dt>
          <dd className="min-w-0 [overflow-wrap:anywhere]">{outline(item, depth + 1)}</dd>
        </div>
      ))}
    </dl>
  );
}
