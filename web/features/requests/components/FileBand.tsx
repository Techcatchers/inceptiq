// A file under an area (DESIGN.md file band): a surface band in the card, its path truncated
// directory-first as a link to the file at the snapshot commit (plain text with no `url`), a copy
// button, and the repo's short name in meta at the right, hidden under a 30rem card.
import { CopyButton } from "@/ui/copy-button";
import { TextLink } from "@/ui/link";
import { repoName } from "../impact";
import type { ImpactFile } from "../impact-schemas";
import { FilePath } from "./FilePath";

export function FileBand({ file, commit }: { file: ImpactFile; commit: string | null }) {
  const path = <FilePath path={file.path} />;
  return (
    <div className="bg-surface px-card-x flex min-w-0 items-center gap-2 py-1.5">
      {file.url ? (
        <TextLink
          href={file.url}
          external
          label={`${file.path}${commit ? ` at ${commit.slice(0, 7)}` : ""}, opens in a new tab`}
          className="text-ink flex min-h-6 min-w-0 items-center no-underline"
        >
          {path}
        </TextLink>
      ) : (
        path
      )}
      <CopyButton text={file.path} label={`Copy path: ${file.path}`} />
      <span
        translate="no"
        className="text-meta text-ink-muted ml-auto whitespace-nowrap @max-[30rem]:hidden"
      >
        {repoName(file.object)}
      </span>
    </div>
  );
}
