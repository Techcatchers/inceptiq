"use client";

// Simulate with readings: the engine's last run failing keeps its numbers, marked stale, with a banner
// to re-run it; then the readings, the person's own card, and the harder cases.
import { useRouter, useSearchParams } from "next/navigation";
import { messageOf } from "@/lib/api/client";
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import { RefreshCw } from "@/ui/icons";
import type { Behaviour, Example } from "../engine-schemas";
import { againLine } from "../approve-generic";
import { casesFrom, crHref } from "../helpers";
import { useMe } from "../hooks";
import type { Cr } from "../schemas";
import { useCases } from "../useCases";
import { ApproveCard } from "./ApproveCard";
import { CasesCard } from "./CasesCard";
import { ExpenseCard } from "./ExpenseCard";
import { OnlookerCard } from "./OnlookerCard";
import { ReadingsCard } from "./ReadingsCard";

export function Simulation({
  cr,
  examples,
  behaviour,
}: {
  cr: Cr;
  examples: Example[];
  behaviour: Behaviour;
}) {
  const router = useRouter();
  const kind = casesFrom(useSearchParams().get("cases"));
  const me = useMe();
  const cases = useCases({ pid: cr.project_id, examples, behaviour, kind });
  const failed = cases.simulation.isError;
  return (
    <>
      {failed && (
        <Banner
          tone="warning"
          title="The engine run didn't finish"
          actions={
            <Button
              variant="secondary"
              isPending={cases.simulation.isFetching}
              onPress={() => void cases.simulation.refetch()}
            >
              <RefreshCw aria-hidden="true" />
              Re-run the engine
            </Button>
          }
        >
          <p>
            {messageOf(cases.simulation.error)} The cases show the last numbers, marked stale.
            Approving waits for a fresh run.
          </p>
        </Banner>
      )}
      <ReadingsCard
        examples={examples}
        approved={behaviour.approval ? behaviour.reading_id : null}
        stale={failed}
      />
      {me === cr.owner.id && (
        <ApproveCard
          crId={cr.id}
          behaviour={behaviour}
          stale={failed}
          archived={Boolean(cr.archived)}
          again={behaviour.approval && cr.contract_version === null ? againLine(cr, true) : null}
        />
      )}
      {/* Who sees commission expense is the API's (the requester, and the department the
          financial-reporting rule matched): never an app-role check here. */}
      {cr.sees_expense && <ExpenseCard cr={cr} behaviour={behaviour} />}
      {me !== cr.owner.id && !cr.sees_expense && <OnlookerCard cr={cr} behaviour={behaviour} />}
      <CasesCard
        kind={kind}
        onKind={(next) => {
          router.replace(crHref(cr.id, "simulate", { cases: next }), { scroll: false });
        }}
        behaviour={behaviour}
        cases={cases}
      />
    </>
  );
}
