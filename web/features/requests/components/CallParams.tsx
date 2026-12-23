// A call's params (what it was given, or a frame it returned): each name, its value rounded with
// the exact value on hover, and where it came from in words. Values are left-aligned and wrap: a param
// can hold a sentence (a decision's words), so the column is never a no-wrap number column.
import { ExactValue } from "@/ui/exact-value";
import { Table, TBody, Td, Th, THead, Tr } from "@/ui/table";
import { figureOf, sourceWords, type CallParam } from "../call-detail";

export function CallParams({ caption, params }: { caption: string; params: CallParam[] }) {
  return (
    <Table caption={caption} dense cols={["35%", "25%", "40%"]}>
      <THead>
        <Th>Param</Th>
        <Th>Value</Th>
        <Th>Source</Th>
      </THead>
      <TBody>
        {params.map((p) => (
          <Tr key={p.name}>
            <Td label="Param">
              <code translate="no" className="font-mono [overflow-wrap:anywhere]">
                {p.name}
              </code>
            </Td>
            <Td label="Value" className="[overflow-wrap:anywhere] tabular-nums">
              <ExactValue {...figureOf(p.value)} />
            </Td>
            <Td label="Source" className="text-ink-muted [overflow-wrap:anywhere]">
              {sourceWords(p.source)}
            </Td>
          </Tr>
        ))}
      </TBody>
    </Table>
  );
}
