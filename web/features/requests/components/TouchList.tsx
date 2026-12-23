// "What it touches" behind Show more: each graph hop from the file's functions,
// as Caller, Callee or Class, with its name and where it is. Paths and lines only, no source.
import { CardBody } from "@/ui/card";
import { ShowMore } from "@/ui/show-more";
import { lineSpan, splitPath } from "../helpers";
import type { FileTouch } from "../impact";
import { Breakable } from "@/ui/breakable";

export function TouchList({ file, touches }: { file: string; touches: FileTouch[] }) {
  return (
    <CardBody className="border-hairline border-t py-3">
      <ShowMore label={`What it touches · ${String(touches.length)}`}>
        <ul aria-label={`What ${file} touches`} className="grid">
          {touches.map(({ touch, label, verb, via }) => (
            <li
              key={`${touch.ref}-${via}`}
              className="border-hairline grid gap-x-4 gap-y-0.5 border-t py-2 first:border-t-0 sm:grid-cols-[5rem_minmax(0,1fr)]"
            >
              <span className="text-ink-muted">{label}</span>
              <span className="grid min-w-0 gap-0.5">
                <code translate="no" className="text-mono font-mono">
                  <Breakable text={touch.name} />
                </code>
                <span className="text-meta text-ink-muted">
                  {verb}{" "}
                  <code translate="no" className="font-mono">
                    {via}
                  </code>{" "}
                  · <span title={touch.path}>{splitPath(touch.path).base}</span>{" "}
                  {lineSpan(touch.start_line, touch.end_line)}
                </span>
              </span>
            </li>
          ))}
        </ul>
      </ShowMore>
    </CardBody>
  );
}
