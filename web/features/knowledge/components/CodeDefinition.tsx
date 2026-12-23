// Code's own text (ADR 0017 §2: no source body is sent): the signature as stored, the docstring, and
// a link to the lines at the indexed commit.
import { TextLink } from "@/ui/link";
import { lines, shortVersion } from "../helpers";
import type { KbEntry } from "../schemas";
import { MonoBlock } from "./MonoBlock";

export function CodeDefinition({ entry }: { entry: KbEntry }) {
  const { node, source } = entry;
  const where = lines(node.start_line, node.end_line);
  return (
    <>
      {entry.signature && <MonoBlock label="Signature" text={entry.signature} />}
      <p>{entry.docstring ?? <span className="text-ink-muted">No docstring.</span>}</p>
      <p className="text-meta text-ink-muted">
        INCEPTIQ keeps no source text in the index.
        {source.url && where && (
          <>
            {" "}
            <TextLink href={source.url} external>
              Open {where} at {shortVersion(source.version)}
            </TextLink>
          </>
        )}
      </p>
    </>
  );
}
