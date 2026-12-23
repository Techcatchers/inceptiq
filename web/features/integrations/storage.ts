// What Integrations keeps in this browser: only a path, never a token, a code or a secret (approved
// build notes). Reconnect returns to the page it started from, but the callback always lands on
// Integrations, so the page remembers where it was for the round trip, in this tab only.
const RETURN = "iq_connect_return";

/** The app's own pages; nothing else is a place to come back to. */
const APP = ["/integrations/", "/settings/"];

export function rememberReturn(path: string): void {
  window.sessionStorage.setItem(RETURN, path);
}

/** Where a reconnect started, once: it's forgotten as it's read. Only a path on this origin, under the
 * app's pages, comes back: `//x`, `/\x` and `https://x` resolve to another origin and are refused. */
export function takeReturn(): string | null {
  const stored = window.sessionStorage.getItem(RETURN);
  window.sessionStorage.removeItem(RETURN);
  if (!stored?.startsWith("/")) return null;
  const url = new URL(stored, window.location.origin);
  if (url.origin !== window.location.origin) return null;
  const inApp = url.pathname === "/" || APP.some((p) => url.pathname.startsWith(p));
  return inApp ? `${url.pathname}${url.search}` : null;
}
