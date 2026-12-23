"use client";

// One request (approved screen 5, layout A): the header on a card band, the tab bar under it, and the
// selected tab's cards on the surface below, all centred on one axis. The header and the tab bar stay
// at the 52rem measure on every tab; only a data tab's cards widen, to 72rem.
// Every person lands on For you; the tab is in the URL, so links and Back work. The CR is polled
// while LOGIQ runs (ADR 0004 §7); when it moves on, every tab reads again. A repo that can't be read
// shows a banner under the header (ADR 0007), and so does an archived request, and one being changed
// or replaced by a follow-up (ADR 0015, LineageBanner). The stage's button lands
// on the card that commits its step (`&at=`, useJump).
import { useRouter, useSearchParams } from "next/navigation";
import { ApiError, messageOf } from "@/lib/api/client";
import { Banner } from "@/ui/banner";
import { ButtonLink } from "@/ui/button";
import { EmptyState } from "@/ui/empty-state";
import { ErrorAlert } from "@/ui/error-alert";
import { cn } from "@/ui/cn";
import { MEASURE, pageWidth } from "@/ui/page";
import { TabBar, Tabs } from "@/ui/tabs";
import { crHref, isDataTab, TABS, tabFrom } from "../helpers";
import { useCr, useRefreshOnChange } from "../hooks";
import { anchorOf } from "../stage";
import { useJump } from "../useJump";
import { useRunControl } from "../useRunControl";
import { ArchivedBanner } from "./ArchivedBanner";
import { CrHeader } from "./CrHeader";
import { CrHeaderSkeleton } from "./CrHeader.skeleton";
import { LineageBanner } from "./LineageBanner";
import { RepoUnreadable } from "./RepoUnreadable";
import { TabPanels } from "./TabPanels";

const BAND = "mx-auto grid grid-cols-[minmax(0,1fr)] gap-4 px-4 pt-6 sm:px-6 sm:pt-8";

export function CrView({ id }: { id: string }) {
  const router = useRouter();
  const cr = useCr(id);
  const data = cr.data;
  const ctl = useRunControl(id, data);
  const tab = tabFrom(useSearchParams().get("tab"));
  useJump(anchorOf);
  useRefreshOnChange(
    id,
    data && `${data.status_at}|${String(data.card_version)}|${data.run.state}`,
  );
  if (cr.isError && !data) {
    const missing = cr.error instanceof ApiError && cr.error.status === 404;
    return (
      <div className={cn("mx-auto px-4 pt-8 sm:px-6", pageWidth("cr"))}>
        {missing ? (
          <EmptyState
            title={`There's no request ${id}`}
            action={
              <ButtonLink variant="secondary" href="/requests/">
                See this project&apos;s requests
              </ButtonLink>
            }
          >
            It may be in another project. Check the project in the top bar.
          </EmptyState>
        ) : (
          <ErrorAlert
            title={`${id} didn't load`}
            message={messageOf(cr.error)}
            onRetry={() => void cr.refetch()}
          />
        )}
      </div>
    );
  }
  const items = TABS.map((t) =>
    t.id === "foryou" && data?.counts.needs_you
      ? {
          ...t,
          count: data.counts.needs_you,
          countLabel: `${String(data.counts.needs_you)} need you`,
        }
      : t,
  );
  return (
    <Tabs
      selected={tab}
      onSelect={(next) => {
        router.push(crHref(id, tabFrom(next)));
      }}
    >
      <div className="bg-card border-hairline border-b">
        <div className={cn(BAND, pageWidth("cr"))}>
          {data ? <CrHeader cr={data} ctl={ctl} tab={tab} /> : <CrHeaderSkeleton />}
          <RepoUnreadable id={id} />
          <TabBar label={`${id} tabs`} items={items} />
        </div>
      </div>
      <div className={cn(BAND, "pb-12", pageWidth(isDataTab(tab) ? "data" : "cr"))}>
        {cr.isError && (
          <Banner tone="warning" title="Live updates paused · reconnecting" className={MEASURE}>
            <p>{messageOf(cr.error)} The page shows what it last read.</p>
          </Banner>
        )}
        {data && <LineageBanner cr={data} />}
        {data?.archived && <ArchivedBanner cr={data} archived={data.archived} />}
        <TabPanels tab={tab} id={id} cr={data} ctl={ctl} />
      </div>
    </Tabs>
  );
}
