// An area's code (DESIGN.md Impact areas), inside the areas card under its row: per file, the file
// band, the area's own function rows, the file's facts as one meta line, then what those functions
// touch. A file in two areas shows in both, with only that area's functions. Never a card in a card.
import { Fragment } from "react";
import { splitPath } from "../helpers";
import { commitOf, touchesOf, type AreaFile } from "../impact";
import type { Impact } from "../impact-schemas";
import { FileBand } from "./FileBand";
import { FileFacts } from "./FileFacts";
import { FunctionRow } from "./FunctionRow";
import { TouchList } from "./TouchList";

export function AreaCode({
  id,
  files,
  impact,
  crId,
  hidden,
}: {
  id: string;
  files: AreaFile[];
  impact: Impact;
  crId: string;
  hidden: boolean;
}) {
  return (
    <div id={id} hidden={hidden} className="border-hairline border-t">
      {files.map(({ file, symbols }) => {
        const { base } = splitPath(file.path);
        const commit = commitOf(impact, file.object);
        const touches = touchesOf({ ...file, symbols }, impact.touches);
        return (
          <Fragment key={`${file.object}:${file.path}`}>
            <FileBand file={file} commit={commit} />
            <ul aria-label={`Functions in ${base}`}>
              {symbols.map((symbol) => (
                <FunctionRow
                  key={symbol.ref}
                  symbol={symbol}
                  reading={impact.reading}
                  file={base}
                  commit={commit}
                />
              ))}
            </ul>
            <FileFacts file={file} crId={crId} line />
            {touches.length > 0 && <TouchList file={base} touches={touches} />}
          </Fragment>
        );
      })}
    </div>
  );
}
