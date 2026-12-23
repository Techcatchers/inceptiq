"use client";

// A link into Simulate with a hash (For you's "see both runs" lands on `#e-<system>` in Evaluation):
// the view renders after the read, so the browser's own jump finds nothing. Once, on arrival, wait a
// few frames for the element, then bring it under the section bar and focus it.
import { useEffect } from "react";

const FRAMES = 60;

export function useHashLanding(ready: boolean) {
  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (!ready || !id) return;
    let left = FRAMES;
    let frame = 0;
    const land = () => {
      const el = document.getElementById(id);
      if (!el) {
        left -= 1;
        if (left > 0) frame = requestAnimationFrame(land);
        return;
      }
      const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      el.scrollIntoView({ block: "start", behavior: still ? "instant" : "smooth" });
      el.focus({ preventScroll: true });
    };
    frame = requestAnimationFrame(land);
    return () => {
      cancelAnimationFrame(frame);
    };
  }, [ready]);
}
