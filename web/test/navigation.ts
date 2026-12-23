// next/navigation for component tests: a router that records pushes, and settable search params and
// pathname. Use with: vi.mock("next/navigation", () => navigationMock);
// `at()` moves the URL and re-renders whoever reads the search params; `follow()` makes push and
// replace move it too, as the router would (undo with `nav.push.mockReset()` and replace's).
import { useSyncExternalStore } from "react";
import { vi } from "vitest";

export const nav = {
  push: vi.fn(),
  replace: vi.fn(),
  params: new URLSearchParams(),
  pathname: "/",
};

const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
};
const params = () => nav.params;

export const navigationMock = {
  useRouter: () => ({ push: nav.push, replace: nav.replace, prefetch: vi.fn() }),
  useSearchParams: () => useSyncExternalStore(subscribe, params, params),
  usePathname: () => nav.pathname,
};

/** Point the mocked router at a URL, e.g. at("/integrations/?connect=github"). */
export function at(url: string): void {
  const parsed = new URL(url, "http://localhost");
  nav.pathname = parsed.pathname;
  nav.params = parsed.searchParams;
  for (const listener of listeners) listener();
}

/** Push and replace move the mocked URL, as the router would. */
export function follow(): void {
  nav.push.mockImplementation((url: string) => {
    at(url);
  });
  nav.replace.mockImplementation((url: string) => {
    at(url);
  });
}
