// What a contract version covers, in counts from its `kb/contracts` row: its decisions, its behaviour
// (scenarios), each system with its roles, and who had to sign.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { plural, roleWords } from "../helpers";
import type { KbContract } from "../schemas";
import { Facts } from "./Facts";

export function ContractCoverCard({ contract: c }: { contract: KbContract }) {
  return (
    <Card>
      <CardHeader className="justify-between">
        <CardTitle>What it covers</CardTitle>
        <p className="text-meta text-ink-muted">As signed, pinned to its fingerprint</p>
      </CardHeader>
      <CardBody>
        <Facts
          facts={[
            { term: "Decisions", value: plural(c.decisions, "decision") },
            { term: "Behaviour", value: plural(c.scenarios, "scenario") },
            {
              term: "Systems",
              value: (
                <ul className="grid gap-1">
                  {c.systems.map((s) => (
                    <li key={s.id}>
                      {s.label}
                      <span className="text-ink-muted">
                        {" "}
                        · {s.roles.map(roleWords).join(", ")} ·{" "}
                        {plural(s.refs.length, "entry", "entries")}
                      </span>
                    </li>
                  ))}
                </ul>
              ),
            },
            {
              term: "Signatures",
              value: c.approved_alone
                ? "Approved alone: no department had to sign"
                : plural(c.signers, "signer"),
            },
          ]}
        />
      </CardBody>
    </Card>
  );
}
