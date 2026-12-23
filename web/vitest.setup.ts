import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

// findBy and waitFor wait 1 s by default; a full parallel run (and CI with coverage) takes longer to
// render a page, so a query that passes alone timed out (CrEditWaiting, 20 Nov). A budget, never a
// retry: vitest's testTimeout (15 s) bounds each test.
configure({ asyncUtilTimeout: 3000 });

// Testing Library only cleans up on its own when Vitest globals are on; we keep them off. Storage goes
// too: the tab's project choice lives there (features/profile).
afterEach(() => {
  cleanup();
  window.localStorage.clear();
  window.sessionStorage.clear();
});

// jsdom has no ResizeObserver; HeroUI's tab bar (its ScrollShadow) watches its size with one.
class NoResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
if (!("ResizeObserver" in globalThis)) globalThis.ResizeObserver = NoResizeObserver;

// jsdom has no Web Animations; React Aria's tab indicator asks for an element's animations.
if (!("getAnimations" in Element.prototype)) {
  Object.defineProperty(Element.prototype, "getAnimations", { value: () => [] });
}

// jsdom has no scrolling or media queries; Home scrolls the composer into view, as reduced motion allows.
for (const name of ["scrollIntoView", "scrollTo"] as const) {
  if (!(name in Element.prototype)) {
    Object.defineProperty(Element.prototype, name, {
      configurable: true,
      writable: true,
      value: () => undefined,
    });
  }
}
if (typeof (window as { matchMedia?: unknown }).matchMedia !== "function") {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    // The current listener methods only; the deprecated addListener pair isn't used here.
    value: (query: string) =>
      ({
        matches: false,
        media: query,
        onchange: null,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
        dispatchEvent: () => false,
      }) as unknown as MediaQueryList,
  });
}
