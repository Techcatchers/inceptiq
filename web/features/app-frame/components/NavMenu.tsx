"use client";

// Below 55rem the nav moves behind Menu; the bell and the avatar stay one tap away (approved frame).
import { usePathname } from "next/navigation";
import { MenuIcon } from "@/ui/icons";
import { Menu } from "@/ui/menu";
import { isCurrent, NAV } from "../helpers";

export function NavMenu() {
  const pathname = usePathname();
  return (
    <Menu
      label="Menu"
      align="end"
      trigger={<MenuIcon aria-hidden="true" className="size-4" />}
      triggerClassName="size-9 justify-center rounded-md px-0 text-ink-muted"
      sections={[
        {
          label: "Go to",
          items: NAV.map((item) => ({
            id: item.href,
            label: item.label,
            textValue: item.label,
            href: item.href,
            current: isCurrent(item.href, pathname),
          })),
        },
      ]}
    />
  );
}
