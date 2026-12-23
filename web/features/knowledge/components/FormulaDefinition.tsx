// A line item's formula as read, and its embedded text behind a disclosure (stale when the formula
// changed after it was embedded).
import { ShowMore } from "@/ui/show-more";
import type { KbEntry } from "../schemas";
import { Ago } from "./Ago";
import { MonoBlock } from "./MonoBlock";

/** Whether the embedded text still matches: true, false, or null when the API couldn't check. */
const CHUNK_WORDS: Record<string, string> = {
  true: "Embedded before the text or the embedding model last changed; the next sync embeds it again,",
  false: "Embedded",
  null: "Embedded (not checked against today's text: its stored details don't read),",
};

export function FormulaDefinition({ entry, formula }: { entry: KbEntry; formula: string }) {
  return (
    <>
      <MonoBlock label="Formula" text={formula} />
      <p className="text-meta text-ink-muted">
        The formula as read <Ago at={entry.node.observed_at} />
      </p>
      {entry.chunk && (
        <ShowMore label="Show the embedded text">
          <p className="text-meta text-ink-muted">
            {CHUNK_WORDS[String(entry.chunk.stale)]} <Ago at={entry.chunk.created_at} />
          </p>
          <p className="whitespace-pre-wrap">{entry.chunk.text}</p>
        </ShowMore>
      )}
    </>
  );
}
