// The meta line above a tab's cards: "Oldest first", "What needs you, as the requirement owner".
import type { ReactNode } from "react";

export function TabIntro({ children }: { children: ReactNode }) {
  return <p className="text-meta text-ink-muted">{children}</p>;
}
