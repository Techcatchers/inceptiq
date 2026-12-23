// A detail view's breadcrumb: Knowledge base › <its tab>.
import { ChevronRight } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { kbHref, type Tab, TABS } from "../helpers";

export function Crumbs({ tab }: { tab: Tab }) {
  return (
    <>
      <TextLink href="/knowledge/" muted>
        Knowledge base
      </TextLink>
      <ChevronRight aria-hidden="true" className="text-ink-subtle size-3" />
      <TextLink href={kbHref({ tab: tab === "sources" ? null : tab })} muted>
        {TABS.find((t) => t.id === tab)?.label}
      </TextLink>
    </>
  );
}
