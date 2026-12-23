// The heading of a card that replaces a control (the repos, connected, declined, the disconnect
// question): focus moves to it when it appears, so a keyboard or screen reader user lands on the
// change (approved build notes). Not a tab stop, so it has no ring.
import type { ReactNode } from "react";

const focus = (el: HTMLHeadingElement | null) => {
  el?.focus();
};

export function FocusTitle({ children, id }: { children: ReactNode; id?: string }) {
  return (
    <h2
      ref={focus}
      id={id}
      tabIndex={-1}
      className="text-headline min-w-0 font-semibold outline-none"
    >
      {children}
    </h2>
  );
}
