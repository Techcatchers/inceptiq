// Decision labels as tags ("D1 D2 D3"): mono, tag size, on surface-muted. Words that aren't a label
// ("the cap, from the request") read as text.
const LABEL = /^D\d+[a-z]?$/;

export function DecisionTags({ labels }: { labels: string[] }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-1 align-baseline">
      {labels.map((l) =>
        LABEL.test(l) ? (
          <span
            key={l}
            translate="no"
            className="text-tag bg-surface-muted rounded-sm px-1 font-mono font-medium"
          >
            {l}
          </span>
        ) : (
          <span key={l} className="text-meta text-ink-muted">
            {l}
          </span>
        ),
      )}
    </span>
  );
}
