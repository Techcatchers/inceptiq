"use client";

// One CR's behaviour contract (ADR 0012 §9): the header and tab
// bar on a card band, the selected tab's cards on the surface below, in the CR page's frame (centred
// on one axis: the header at 52rem on every tab, the data tabs' cards at the 80rem shell; 17 Nov). The
// tab, the open matrix cell, the version and the flow's view and trace are in the URL, so links and Back work. The
// contract, the simulation, the CR and the people load together. Until PACTIQ builds a contract the
// API answers 404: "No contract yet". The CR stage's Sign contract lands on the Sign card (`&at=sign`).
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import { usePeople } from "@/features/profile/hooks";
import { ApiError } from "@/lib/api/client";
import { useCr } from "@/features/requests/hooks";
import { useJump } from "@/features/requests/useJump";
import { TabBar, Tabs } from "@/ui/tabs";
import { ContractContext, type ContractView as View } from "../context";
import { tabFigure } from "../conformance";
import {
  contractHref,
  isDataTab,
  tabFrom,
  tabItems,
  withParams,
  type ContractTab,
} from "../helpers";
import { useContract, usePinnedSimulation } from "../hooks";
import { useSign } from "../useSign";
import { ContractHeader } from "./ContractHeader";
import { ContractMissing } from "./ContractMissing";
import { BAND, FOCUS_CARD, main } from "./layout";
import { TabPanels } from "./TabPanels";
import { VersionNotice } from "./VersionNotice";

/** The CR stage's Sign contract lands on the Sign card's heading (`&at=sign`). */
const signAnchor = (at: string) => (at === "sign" ? FOCUS_CARD : null);

export function ContractView({ id }: { id: string }) {
  const router = useRouter();
  const params = useSearchParams();
  const tab = tabFrom(params.get("tab"));
  const contract = useContract(id);
  const simulation = usePinnedSimulation(id, contract.data?.simulation_id);
  const cr = useCr(id);
  const people = usePeople();
  useJump(signAnchor);
  const [focus, setFocus] = useState<string | null>(null);
  // After a signature, focus moves to the Overview's new focus card (or the title).
  const signing = useSign(contract.data, () => {
    setFocus(FOCUS_CARD);
  });
  const [outlined, setOutlined] = useState<string | null>(null);
  const clearFocus = useCallback(() => {
    setFocus(null);
  }, []);

  if (!contract.data)
    return (
      <ContractMissing
        id={id}
        tab={tab}
        cr={cr.data}
        pending={contract.isPending}
        error={contract.error}
        retry={() => void contract.refetch()}
      />
    );

  const go = (next: ContractTab, extra: Record<string, string> = {}) => {
    router.push(contractHref(id, next, extra));
  };
  const view: View = {
    id,
    contract: contract.data,
    sim: simulation.data,
    simPending: simulation.isPending,
    simMissing: simulation.error instanceof ApiError && simulation.error.status === 404,
    simError: simulation.error,
    simRetry: () => void simulation.refetch(),
    cr: cr.data,
    people: people.data ?? [],
    params,
    focusOn: setFocus,
    setParams: (patch) => {
      router.replace(`/requests/contract/?${withParams(params, patch)}`, { scroll: false });
    },
    focus,
    clearFocus,
    outlined,
    outline: setOutlined,
    signing,
  };
  const wide = isDataTab(tab);
  return (
    <ContractContext value={view}>
      <Tabs
        selected={tab}
        onSelect={(next) => {
          go(tabFrom(next));
        }}
      >
        <div className="bg-card border-hairline border-b">
          <div className={BAND}>
            <ContractHeader />
            <TabBar
              label={`${id} contract sections`}
              items={tabItems(view.contract, tabFigure(view.contract))}
            />
          </div>
        </div>
        <div className={main(wide)}>
          <VersionNotice />
          <TabPanels tab={tab} />
        </div>
      </Tabs>
    </ContractContext>
  );
}
