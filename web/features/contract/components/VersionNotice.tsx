"use client";

// A link to an older version (&v=1) while a newer one is current: that version was superseded, its
// signatures don't carry over, and this page shows the current one. Note: the API serves only the
// current version, so an old one's own page waits for a route that reads it.
import { Banner } from "@/ui/banner";
import { MEASURE } from "@/ui/page";
import { useContractView } from "../context";
import { ContractLink } from "./ContractLink";

export function VersionNotice() {
  const { contract, params } = useContractView();
  const asked = Number(params.get("v"));
  if (!asked || asked === contract.version) return null;
  const known = contract.history.some((v) => v.version === asked);
  return (
    <Banner
      tone="neutral"
      className={MEASURE}
      title={known ? `v${String(asked)} was superseded` : `There's no v${String(asked)}`}
    >
      <p>
        {known ? `Its signatures don't carry over. ` : ""}This is v{contract.version}, the current
        version. <ContractLink tab="history">See the history</ContractLink>
      </p>
    </Banner>
  );
}
