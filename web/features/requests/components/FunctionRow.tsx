// One function (DESIGN.md function row): a hairline-ruled row on the areas' grid, never a card in a
// card. Its name in mono, LOGIQ's state mark in the state column, LOGIQ's note and the lines it cited,
// then one meta line: the function's lines and why it matched (the Linker's words, the request's). A
// function ranked past the functions LOGIQ reads says so. No source text.
import { Breakable } from "@/ui/breakable";
import { StateMark } from "@/ui/state-mark";
import { ROW_GRID, STATE_CELL, TEXT_CELL } from "../area-grid";
import { ordinal } from "../helpers";
import { matchedBy, stateOf } from "../impact";
import type { Impact, ImpactSymbol } from "../impact-schemas";
import { CodeLines } from "./CodeLines";
import { InkWords } from "./InkWords";

// Bound to the words either side, so a "·" never starts or ends a line (Core principle 7).
const DOT = " · ";

export function FunctionRow({
  symbol,
  reading,
  file,
  commit,
}: {
  symbol: ImpactSymbol;
  reading: Impact["reading"];
  file: string;
  commit: string | null;
}) {
  const state = stateOf(symbol, reading);
  const { note } = symbol;
  const { meaning, words } = matchedBy(symbol.why);
  return (
    <li className={`border-hairline border-t ${ROW_GRID}`}>
      <code translate="no" className={`text-mono font-mono font-semibold ${TEXT_CELL}`}>
        <Breakable text={symbol.name} />
      </code>
      <StateMark kind={state} className={STATE_CELL} />
      {note && (
        <p className={`max-w-[62ch] text-pretty ${TEXT_CELL}`}>
          <span className="font-medium">LOGIQ:</span> {note.why}
        </p>
      )}
      {note && note.lines.length > 0 && (
        <p className={`text-ink-muted flex flex-wrap items-baseline gap-x-2 ${TEXT_CELL}`}>
          Cited{" "}
          <code translate="no" className="text-mono text-ink font-mono">
            {file}
          </code>
          <CodeLines lines={note.lines} url={note.url} file={file} commit={commit} />
        </p>
      )}
      {state === "ranked" && (
        <p className={`text-ink-muted ${TEXT_CELL}`}>
          Ranked {ordinal(symbol.rank)}, past the functions LOGIQ reads for one request.
        </p>
      )}
      <p className={`text-meta text-ink-muted text-pretty ${TEXT_CELL}`}>
        <span className="whitespace-nowrap tabular-nums">
          Lines {symbol.start_line}–{symbol.end_line}
        </span>
        {meaning.length > 0 && (
          <>
            {DOT}Matched by meaning: <InkWords words={meaning} />
          </>
        )}
        {words.length > 0 && (
          <>
            {DOT}Matches your words: <InkWords words={words} />
          </>
        )}
      </p>
    </li>
  );
}
