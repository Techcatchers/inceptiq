"use client";

// The browser tab's title, set from the client: a static export can't give each project its own
// metadata. Home and the project-scoped pages lead with the project ("Comp plan FY27 · Home ·
// INCEPTIQ"); with no parts the route's static title stands. Next streams a route's metadata after the
// page mounts, so a later title from the route is noted and replaced while mounted, and put back on
// unmount, unless something else has set the title since.
import { useEffect } from "react";

export function useDocumentTitle(parts: string[] | null): void {
  const title = parts ? [...parts, "INCEPTIQ"].join(" · ") : null;
  useEffect(() => {
    if (!title) return undefined;
    let route = document.title;
    const apply = () => {
      if (document.title === title) return;
      route = document.title;
      document.title = title;
    };
    apply();
    const watch = new MutationObserver(apply);
    watch.observe(document.head, { subtree: true, childList: true, characterData: true });
    return () => {
      watch.disconnect();
      if (document.title === title) document.title = route;
    };
  }, [title]);
}
