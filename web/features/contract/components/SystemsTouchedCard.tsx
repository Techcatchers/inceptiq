"use client";

// Systems this change touches (DESIGN.md, 15 Nov): one row per system, then the connected systems the
// change doesn't touch, collapsed. Every word and count comes from the contract (ADR 0012 §9: the same
// list risk reads), never model-stated.
import { Card, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { ShowMore } from "@/ui/show-more";
import { useContractView, useFocusTarget } from "../context";
import { changes } from "../helpers";
import { TouchedRow } from "./TouchedRow";

export const SYSTEMS_CARD = "systems-touched";

export function SystemsTouchedCard() {
  const { contract } = useContractView();
  useFocusTarget(SYSTEMS_CARD);
  const n = contract.systems.length;
  const m = contract.systems.filter(changes).length;
  const untouched = contract.untouched;
  return (
    <Card
      id={SYSTEMS_CARD}
      tabIndex={-1}
      className="focus-visible:outline-accent outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
    >
      <CardHeader className="pb-3">
        <CardTitle>Systems this change touches</CardTitle>
        <span className="text-meta text-ink-muted ml-auto">
          {n} touched
          {` · ${m === n ? `changes in all ${String(n)}` : `changes in ${String(m)}`}`}
        </span>
      </CardHeader>
      <ul className="border-hairline divide-hairline divide-y border-t">
        {contract.systems.map((s) => (
          <TouchedRow key={s.id} system={s} />
        ))}
      </ul>
      {untouched.length > 0 && (
        <CardFooter>
          <ShowMore label={`Not touched: ${untouched.map((u) => u.system).join(", ")}`}>
            <ul className="grid gap-1">
              {untouched.map((u) => (
                <li key={u.system}>
                  <strong className="font-semibold">{u.system}</strong>
                  <span className="text-ink-muted"> · {u.why}</span>
                </li>
              ))}
            </ul>
          </ShowMore>
        </CardFooter>
      )}
    </Card>
  );
}
