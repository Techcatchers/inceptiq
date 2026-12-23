// The Contract page before there's a contract to show: its skeleton while it loads (the header at the
// 52rem measure, the cards at the tab's width), "No contract yet" on the API's 404, or what failed with
// Try again (at the measure).
import type { Cr } from "@/features/requests/schemas";
import { ApiError, messageOf } from "@/lib/api/client";
import { ErrorAlert } from "@/ui/error-alert";
import { isDataTab, type ContractTab } from "../helpers";
import { ContractCrumbs } from "./ContractCrumbs";
import { ContractHeaderSkeleton } from "./ContractHeader.skeleton";
import { BAND, main } from "./layout";
import { NoContract } from "./NoContract";
import { TabPanelSkeleton } from "./TabPanel.skeleton";

export function ContractMissing({
  id,
  tab,
  cr,
  pending,
  error,
  retry,
}: {
  id: string;
  tab: ContractTab;
  cr: Cr | undefined;
  pending: boolean;
  error: unknown;
  retry: () => void;
}) {
  const missing = error instanceof ApiError && error.status === 404;
  const wide = pending && isDataTab(tab);
  return (
    <>
      <div className="bg-card border-hairline border-b">
        <div className={`${BAND} pb-6`}>
          {pending ? (
            <ContractHeaderSkeleton />
          ) : (
            <div className="grid gap-1">
              <ContractCrumbs id={id} />
              <h1 className="text-headline font-semibold">Behaviour contract</h1>
            </div>
          )}
        </div>
      </div>
      <div className={main(wide)} aria-busy={pending || undefined}>
        {pending && <TabPanelSkeleton tab={tab} />}
        {missing && !pending && <NoContract id={id} cr={cr} />}
        {Boolean(error) && !missing && !pending && (
          <ErrorAlert
            title={`${id}'s contract didn't load`}
            message={messageOf(error)}
            onRetry={retry}
          />
        )}
      </div>
    </>
  );
}
