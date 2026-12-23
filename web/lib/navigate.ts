// Leaving the app for another site (the GitHub connect flow, ADR 0002 §4). Only https: URLs go: a
// redirect URL comes from the API, and an http: or javascript: one is refused, loudly.
import { z } from "zod";

export const HttpsUrl = z.url({ protocol: /^https$/ });

export function leaveFor(
  url: string,
  // A seam for tests, which can't navigate jsdom away.
  go: (url: string) => void = (to) => {
    window.location.assign(to);
  },
): void {
  go(HttpsUrl.parse(url));
}
