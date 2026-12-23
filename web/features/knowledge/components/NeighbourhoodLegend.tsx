// The neighbourhood's legend, in words, so the line style never carries meaning alone: solid is a
// resolved link, dashed one matched by name only (named only when one shows). It hides with the edges
// under 40rem, where each node says it instead.
export function NeighbourhoodLegend({ heuristic }: { heuristic: boolean }) {
  return (
    <p className="border-hairline px-card-x text-meta text-ink-muted flex flex-wrap gap-x-4 gap-y-1 border-t py-3 max-sm:hidden">
      <span className="inline-flex items-center gap-1.5">
        <span aria-hidden="true" className="border-ink-subtle inline-block w-6 border-t" />
        Resolved link
      </span>
      {heuristic && (
        <span className="inline-flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="border-ink-subtle inline-block w-6 border-t border-dashed"
          />
          Matched by name only
        </span>
      )}
      <span>Arrows point the way the link reads: caller to called, formula to what it reads.</span>
    </p>
  );
}
