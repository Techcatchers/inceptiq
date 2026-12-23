// "From the code": one meta line under a question LOGIQ raised from the code,
// with the path (directory truncated first) and the cited lines. An author question has the file only
// (ADR 0008 §4: no blame is kept, so no line is invented); then the path itself links to the file.
import { Code } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { splitPath } from "../helpers";
import type { Question } from "../schemas";
import { CodeLines } from "./CodeLines";
import { FilePath } from "./FilePath";

export function FromTheCode({ code }: { code: NonNullable<Question["code"]> }) {
  const lines = code.lines.length > 0;
  const path = <FilePath path={code.path} />;
  return (
    <p className="text-ink-muted flex min-w-0 items-center gap-x-2">
      <Code aria-hidden="true" className="size-4 shrink-0" />
      <span className="shrink-0">From the code:</span>
      {!lines && code.url ? (
        <TextLink
          href={code.url}
          external
          label={`${code.path}, opens in a new tab`}
          className="flex min-w-0 items-center no-underline"
        >
          {path}
        </TextLink>
      ) : (
        path
      )}
      {lines && (
        <span className="shrink-0">
          <CodeLines lines={code.lines} url={code.url} file={splitPath(code.path).base} />
        </span>
      )}
    </p>
  );
}
