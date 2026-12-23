"use client";

// Also matched your words (the approved impact-areas design): the request's own text hits
// that fall in no area, on the areas' grid, so the state mark starts at the same x. Each row: the
// function's name over its path, LOGIQ's state mark, its note (or why it wasn't read), and the words it
// matched. The first 3, then ui/row-list-more: one press shows the rest, focus moves to the first new
// row, and "Showing 4 of 4" is said once. No card when there are none.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { ShowMoreRows, useShowMore } from "@/ui/row-list-more";
import { count, wordHits } from "../impact";
import type { Impact } from "../impact-schemas";
import { WordHitRow } from "./WordHitRow";

const SHOWN = 3;

export function WordHitsCard({ impact }: { impact: Impact }) {
  const hits = wordHits(impact).flatMap(({ file, symbols }) => symbols.map((s) => ({ file, s })));
  const paging = useShowMore(hits.length, {
    initial: SHOWN,
    page: hits.length,
    focus: (i) => {
      document.querySelector<HTMLElement>(`[data-hit="${String(i)}"]`)?.focus();
    },
  });
  if (hits.length === 0) return null;
  return (
    <Card className="@container">
      <CardHeader>
        <CardTitle className="flex-[1_1_12rem]">Also matched your words</CardTitle>
        <span className="text-meta text-ink-muted">
          {count(hits.length, "function")} outside the areas
        </span>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">Your own words found these too, outside the areas above.</p>
      </CardBody>
      <ul aria-label="Functions your words matched">
        {hits.slice(0, paging.shown).map(({ file, s }, i) => (
          <WordHitRow key={s.ref} index={i} symbol={s} file={file} impact={impact} />
        ))}
      </ul>
      {paging.more && (
        <div className="border-hairline px-card-x border-t py-1">
          <ShowMoreRows
            onPress={paging.more}
            label={`Show ${String(hits.length - paging.shown)} more`}
          />
        </div>
      )}
      <p role="status" className="sr-only">
        {paging.status}
      </p>
    </Card>
  );
}
