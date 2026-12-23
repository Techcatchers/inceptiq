// What the behaviour pays the hero deal, from the engine; or, while a decision was answered in words,
// that there's no figure yet and why (no figure on a guess). A credit posted after the payout keeps
// the payout and flags the variance (S9).
import type { Behaviour } from "../engine-schemas";
import { flagLabel, formulaOf, paidLine, unpricedLine } from "../helpers";

export function BehaviourPays({ behaviour }: { behaviour: Behaviour }) {
  const { payout } = behaviour;
  const why = unpricedLine(behaviour.unpriced);
  if (why || !payout) return <p className="text-warning">{why ?? "No figure yet."}</p>;
  const flags = payout.flags.filter((f) => f !== "credit_after_payout").map(flagLabel);
  const paid = paidLine(payout);
  return (
    <p className="tabular-nums">
      Under it, {behaviour.example_id} pays {formulaOf(payout)}
      {flags.length > 0 && `, flagged ${flags.join(" and ")}`}
      {paid && `: ${paid}`}.
    </p>
  );
}
