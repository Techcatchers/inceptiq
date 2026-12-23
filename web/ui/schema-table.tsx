// The proposed structure's table (DESIGN.md, Proposed structure): each new object in mono with its
// kind, its shape, where it lives and, on Simulate, whether the runs agreed on it. A plain ui/table,
// so it stacks into labelled blocks on phones.
import { AgreementMark, type Agreement } from "./agreement-mark";
import { Table, TBody, Td, Th, THead, Tr } from "./table";

export interface SchemaRow {
  /** The object's name: `loyalty_tier`, `Loyalty Eligible?`. */
  name: string;
  /** "New table", "New line item", "New column". */
  kind: string;
  /** "customer, tier, since", "Boolean, by Customer". */
  shape: string;
  /** "uat-db", "IQ Revenue Plan · REV01". */
  where: string;
  agreement?: { agreement: Agreement; label: string };
}

export function SchemaTable({ caption, rows }: { caption: string; rows: SchemaRow[] }) {
  const runs = rows.some((r) => r.agreement);
  return (
    <Table caption={caption}>
      <THead>
        <Th>New object</Th>
        <Th>Shape</Th>
        <Th>Where</Th>
        {runs && <Th>Runs</Th>}
      </THead>
      <TBody>
        {rows.map((r) => (
          <Tr key={`${r.where}/${r.name}`}>
            <Td label="New object" wide>
              <code translate="no" className="text-mono font-mono">
                {r.name}
              </code>{" "}
              <span className="text-meta text-ink-muted">{r.kind}</span>
            </Td>
            <Td label="Shape">{r.shape}</Td>
            <Td label="Where">{r.where}</Td>
            {runs && (
              <Td label="Runs">
                {r.agreement && (
                  <AgreementMark agreement={r.agreement.agreement}>
                    {r.agreement.label}
                  </AgreementMark>
                )}
              </Td>
            )}
          </Tr>
        ))}
      </TBody>
    </Table>
  );
}
