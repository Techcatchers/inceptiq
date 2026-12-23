// One file where the change lands: its path (linking to the file at the
// snapshot commit when the API gives a `url`) and repo, a ruled row per chosen function, what those
// functions touch behind Show more, and the file's facts.
import { Badge } from "@/ui/badge";
import { Card, CardHeader, CardTitle } from "@/ui/card";
import { CopyButton } from "@/ui/copy-button";
import { TextLink } from "@/ui/link";
import { splitPath } from "../helpers";
import { commitOf, repoName, touchesOf } from "../impact";
import type { Impact, ImpactFile } from "../impact-schemas";
import { FileFacts } from "./FileFacts";
import { FilePath } from "./FilePath";
import { FunctionRow } from "./FunctionRow";
import { TouchList } from "./TouchList";

export function FileCard({
  file,
  impact,
  crId,
}: {
  file: ImpactFile;
  impact: Impact;
  crId: string;
}) {
  const { base } = splitPath(file.path);
  const commit = commitOf(impact, file.object);
  const touches = touchesOf(file, impact.touches);
  const path = <FilePath path={file.path} />;
  return (
    <Card>
      <CardHeader className="flex-nowrap">
        <CardTitle as="h3" className="flex min-w-0 flex-1 items-center gap-1">
          {file.url ? (
            <TextLink
              href={file.url}
              external
              label={`${file.path}${commit ? ` at ${commit.slice(0, 7)}` : ""}, opens in a new tab`}
              className="flex min-w-0 items-center no-underline"
            >
              {path}
            </TextLink>
          ) : (
            path
          )}
          <CopyButton text={file.path} label={`Copy path: ${file.path}`} />
        </CardTitle>
        <Badge className="shrink-0">{repoName(file.object)}</Badge>
      </CardHeader>
      <ul aria-label={`Functions in ${base}`} className="mt-3">
        {file.symbols.map((symbol) => (
          <FunctionRow
            key={symbol.ref}
            symbol={symbol}
            reading={impact.reading}
            file={base}
            commit={commit}
          />
        ))}
      </ul>
      {touches.length > 0 && <TouchList file={base} touches={touches} />}
      <FileFacts file={file} crId={crId} />
    </Card>
  );
}
