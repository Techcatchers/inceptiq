"use client";

// The run failed (`state` error or schema_invalid): the reason, that the last results that finished
// stay below chipped Stale, and that approving waits for a fresh run. It has no button: Try again is
// the stage's, at the top (the cr-stage-cta design), and the banner says so to whoever
// may run it. An admin also sees why the frame was refused, just below
// the banner rather than in its alert (up to 20 long lines): plain text from the API (it undoes its own
// escaping), rendered as text, never HTML.
import { formatExact, formatRelative } from "@/lib/dates";
import { Banner } from "@/ui/banner";
import type { CrSimulation } from "../schemas";
import { reasonOf } from "../run-failed";
import { RefusalList } from "./RefusalList";

/** Where focus moves when a run this page started fails. */
export const FAILED_ID = "simulate-failed";
export function RunFailedBanner({
  sim,
  steer,
  stale,
}: {
  sim: CrSimulation;
  steer: boolean;
  /** The last ok results are on screen, below. */
  stale: boolean;
}) {
  return (
    <div id={FAILED_ID} tabIndex={-1} className="grid gap-3 outline-none">
      <Banner
        tone="danger"
        title={
          <>
            PROTOLAB&apos;s run didn&apos;t finish{" "}
            <time dateTime={sim.at} title={formatExact(sim.at)}>
              {formatRelative(sim.at)}
            </time>
          </>
        }
      >
        <p className="max-w-[68ch]">
          {reasonOf(sim)}{" "}
          {stale
            ? "The results below are from the last run that finished, marked stale. Approving waits for a fresh run."
            : "There are no results to show yet. Approving waits for a run that finishes."}
          {steer && " Try again is at the top of the page."}
        </p>
      </Banner>
      {sim.refusals?.length ? <RefusalList lines={sim.refusals} /> : null}
    </div>
  );
}
