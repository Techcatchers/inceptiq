// A resource's stored version and its age (DESIGN.md, Knowledge base: freshness is the stored version
// and the last sync's own result, never "Up to date"): "at 0993447 · read 2 days ago", "revision
// 14 Nov 09:39 · read 5 days ago", "No revision · tried 5 days ago", or "Not read yet". SHAs as they
// are; times relative, exact on hover.
import { shortRef } from "../helpers";
import type { KbResource } from "../schemas";
import { Ago } from "./Ago";
import { Version } from "./Version";

/** One resource's line, or a source's (`resources` of several): each repo's commit by name, then
 * the newest read. A source's models say only when they were read. */
export function ReadLine({ resources, named }: { resources: KbResource[]; named?: boolean }) {
  const read = resources.filter((r) => r.synced_at !== null);
  const latest = read
    .map((r) => r.synced_at ?? "")
    .sort()
    .pop();
  if (!latest) return <>Not read yet</>;
  const one = resources.length === 1 ? resources[0] : undefined;
  const shown = named ? read.filter((r) => r.kind === "repo" && r.version) : [];
  const tried = one?.status === "failed";
  return (
    <>
      {one && !named && (
        <>
          {one.version ? (
            <Version version={one.version} />
          ) : (
            <>{one.kind === "repo" ? "No commit" : "No revision"}</>
          )}
          <span aria-hidden="true"> · </span>
        </>
      )}
      {shown.map((r) => (
        <span key={r.ref}>
          <Version version={r.version ?? ""} named={shortRef(r.ref)} />
          <span aria-hidden="true"> · </span>
        </span>
      ))}
      <Ago at={latest} prefix={tried ? "tried" : "read"} />
    </>
  );
}
