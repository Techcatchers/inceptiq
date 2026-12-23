"use client";

// A link to a part of this contract (a tab, a matrix cell): a real link, so Cmd-click and middle-click
// open it elsewhere. Pressed here, it also names the card to focus once that tab shows it, and the
// system whose code path to outline in the flow.
import type { ReactNode } from "react";
import { TextLink } from "@/ui/link";
import { useContractView } from "../context";
import { contractHref, type ContractTab } from "../helpers";

export function ContractLink({
  tab,
  extra,
  focus,
  outline,
  className,
  children,
}: {
  tab: ContractTab;
  extra?: Record<string, string>;
  focus?: string;
  outline?: string;
  className?: string;
  children: ReactNode;
}) {
  const view = useContractView();
  return (
    <TextLink
      href={contractHref(view.id, tab, extra)}
      className={className}
      onPress={() => {
        if (outline) view.outline(outline);
        if (focus) view.focusOn(focus);
      }}
    >
      {children}
    </TextLink>
  );
}
