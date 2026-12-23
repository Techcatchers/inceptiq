"use client";

// Drafts (DESIGN.md, Drafts card): one card per system, suggested only where the rule lives. Each
// lists its changes, then the assertions that prove them in that app's own terms. Nothing is applied.
// A change target with no draft shows its assertions; a consumer gets a muted card: no changes
// suggested.
import { Card, CardBody } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";
import { useContractView } from "../context";
import { changes } from "../helpers";
import { DraftCard } from "./DraftCard";

export function DraftsTab() {
  const { contract } = useContractView();
  const drafts = contract.drafts;
  const undrafted = contract.systems.filter((s) => changes(s) && s.assertions.length > 0);
  if (drafts.length === 0 && undrafted.length === 0)
    return (
      <EmptyState title="No drafts on this version">
        PROTOLAB&apos;s suggested changes and the assertions that prove them show here, by system,
        once they&apos;re on the contract.
      </EmptyState>
    );
  const owners = contract.systems.filter(changes).map((s) => s.label);
  return (
    <>
      <p className="text-meta text-ink-muted max-w-[72ch]">
        Drafts are grouped by system and suggested only where the rule lives. Each lists its
        changes, then the assertions that prove them in that app&apos;s own terms, with expected
        values from the runs. Nothing is applied.
      </p>
      {contract.systems.map((s) => {
        const mine = drafts.filter((d) => d.system === s.id);
        if (mine.length || undrafted.includes(s))
          return <DraftCard key={s.id} system={s} drafts={mine} />;
        if (!s.roles.includes("consumer")) return null;
        return (
          <Card key={s.id} variant="muted">
            <CardBody className="pt-card-y">
              <p>
                <strong className="font-semibold">{s.label}</strong>
                <span className="text-ink-muted">
                  {" "}
                  · No changes suggested: the rule lives in{" "}
                  {owners.join(" and ") || "another system"}.
                </span>
              </p>
            </CardBody>
          </Card>
        );
      })}
    </>
  );
}
