"use client";

// /requests/ with no request chosen: the current project's
// requests on four tabs, each with its count as searched. My requests: the open ones you raised.
// Involved: the open ones others raised that involve you, as the People tab reads it (your department,
// a question routed to you, a tag). Completed: approved for development or closed, yours and the ones
// involving you. Archived: archived, yours or involving you, and on no other list. Under the tabs the
// toolbar, then one flat list. All of it lives in the URL (list-state): a tab change is a push, the
// rest a replace. The project line says which project; with none chosen in this tab (and more than
// one), the page asks for one on Home first. The page is at `data` (72rem): its list has columns.
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { useCurrentProject } from "@/features/profile/hooks";
import { useDocumentTitle } from "@/lib/title";
import { NeedsProject } from "@/ui/needs-project";
import { Page, PageHeader } from "@/ui/page";
import { Skeleton } from "@/ui/skeleton";
import { TabBar, TabPanel, Tabs } from "@/ui/tabs";
import { useSearchText } from "@/ui/use-search-text";
import { namesOf } from "../list-filters";
import { LISTS, listHref, listStateFrom, onTab, type Go, type ListState } from "../list-state";
import { useCrList } from "../useCrList";
import { RequestList } from "./RequestList";
import { RequestsToolbar } from "./RequestsToolbar";

export function RequestsIndex() {
  const router = useRouter();
  const { project, needsChoice, pending } = useCurrentProject();
  const s = listStateFrom(useSearchParams());
  useDocumentTitle(project ? [project.name, "Requests"] : null);
  const crs = useCrList(project?.id, s);
  // Each change lands on the latest state asked for, not this render's: a second change made
  // before the first navigation re-renders (a toggle, then Sort; typing, then the toggle inside the
  // pause) keeps the first. Cleared once the URL holds what was asked, so Back is read as it is.
  const asked = useRef<ListState | null>(null);
  useEffect(() => {
    if (asked.current && listHref(asked.current) === listHref(s)) asked.current = null;
  });
  const go: Go = (patch, how) => {
    const next = { ...(asked.current ?? s), ...patch };
    asked.current = next;
    if (how === "push") router.push(listHref(next));
    else router.replace(listHref(next), { scroll: false });
  };
  const [text, setText] = useSearchText(s.q, (q) => {
    go({ q: q.trim() });
  });
  const { counts } = crs;
  if (needsChoice) {
    return (
      <Page width="cr">
        <PageHeader title="Requests" />
        <NeedsProject noun="Requests" />
      </Page>
    );
  }
  return (
    // One shrinkable column: on a phone the four list tabs scroll inside the bar, never the page.
    <Page width="data" className="grid-cols-[minmax(0,1fr)]">
      <PageHeader
        title="Requests"
        project={project}
        // The project line's place while the project loads, so the tabs never move down.
        meta={pending && <Skeleton aria-hidden="true" className="h-lh w-40 rounded-sm" />}
      />
      <Tabs
        selected={s.list}
        onSelect={(next) => {
          const list = LISTS.find((l) => l.id === next)?.id ?? "mine";
          go(onTab(list), "push");
        }}
      >
        <TabBar
          label="Requests"
          items={LISTS.map((l) => ({
            ...l,
            meta: counts && String(counts[l.id]),
            name: counts && `${l.label}, ${String(counts[l.id])}`,
            metaHold: true,
          }))}
        />
        <TabPanel id={s.list} className="grid gap-4 pt-4">
          <RequestsToolbar
            s={s}
            go={go}
            first={crs.first}
            labels={crs.labels}
            text={text}
            setText={setText}
          />
          <RequestList
            s={s}
            go={go}
            crs={crs}
            names={namesOf(s, crs.labels)}
            project={project?.name ?? "this project"}
            pending={pending}
          />
        </TabPanel>
      </Tabs>
    </Page>
  );
}
