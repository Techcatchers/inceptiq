"use client";

// The destinations, from 55rem up (below it they're in NavMenu). The current page is marked.
import Link from "next/link";
import { usePathname } from "next/navigation";
import { isCurrent, NAV } from "../helpers";

export function MainNav() {
  const pathname = usePathname();
  return (
    <nav aria-label="Main" className="tablet:flex ml-4 hidden gap-1">
      {NAV.map((item) => {
        const active = isCurrent(item.href, pathname);
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={
              active
                ? "bg-surface-muted text-ink inline-flex h-8 items-center rounded-sm px-2 font-medium whitespace-nowrap"
                : "text-ink-muted hover:bg-surface-muted hover:text-ink inline-flex h-8 items-center rounded-sm px-2 whitespace-nowrap"
            }
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
