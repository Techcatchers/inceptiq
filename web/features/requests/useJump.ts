"use client";

// The stage's button jumps to the card that commits its step (`&at=approve`, `&at=sign`,
// `&at=question:<id>`): on arrival, and on a click while already on the tab, the card's heading scrolls
// into view (instantly under reduced motion) and takes focus. Then `at` leaves the URL, so Back and a
// reload don't jump again. The card may still be loading: it's looked for every 100 ms, for 5 s.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";

const EVERY_MS = 100;
const TRIES = 50;

/** `resolve` maps an `at` to the heading's element id (a module-level function, so it's stable). */
export function useJump(resolve: (at: string) => string | null) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const at = params.get("at");
  useEffect(() => {
    if (!at) return;
    const id = resolve(at);
    let tries = 0;
    const timer = setInterval(() => {
      const target = id ? document.getElementById(id) : null;
      tries += 1;
      if (!target && tries < TRIES) return;
      clearInterval(timer);
      if (target) {
        const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        target.scrollIntoView({ block: "start", behavior: still ? "auto" : "smooth" });
        target.focus({ preventScroll: true });
      }
      const rest = new URLSearchParams(params);
      rest.delete("at");
      router.replace(`${pathname}?${rest.toString()}`, { scroll: false });
    }, EVERY_MS);
    return () => {
      clearInterval(timer);
    };
  }, [at, params, pathname, resolve, router]);
}
