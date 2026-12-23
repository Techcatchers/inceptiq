// Cited lines ("L58 L61–L64"), linking to the file at the snapshot commit when the API gives a `url`
// (built by the code plugin, never here); plain text otherwise. Line numbers only, no source text.
import { TextLink } from "@/ui/link";
import { formatLines, spokenLines } from "../helpers";

export function CodeLines({
  lines,
  url,
  file,
  commit,
}: {
  lines: number[];
  url: string | null;
  /** The file's name, for the link's label. */
  file: string;
  commit?: string | null;
}) {
  const text = formatLines(lines).join(" ");
  if (!url) return <span className="text-mono font-mono tabular-nums">{text}</span>;
  const at = commit ? ` at ${commit.slice(0, 7)}` : "";
  return (
    <TextLink
      href={url}
      external
      label={`${file} ${spokenLines(lines)}${at}, opens in a new tab`}
      className="text-mono font-mono tabular-nums"
    >
      {text}
    </TextLink>
  );
}
