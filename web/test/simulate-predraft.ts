// A simulation PROTOLAB 0.2.0 made, before it drafted changes:
// every run's draft is null, the plan's revision is Anaplan's lastModified (an ISO time with "+0000",
// three days before now), and its cited formulas include a long one and an empty one. Synthetic only.
import type { SimOut } from "./simulate1061";

/** A balance-sheet total long enough to wrap, with spaces around its operators. */
export const LONG_FORMULA =
  "Accounts Payable + Accrued Liabilities + Short-Term Loans + Current Portion of Long-Term Debt + Deferred Revenue + Income Tax Payable + Bonds Outstanding";

/** Three days before now, as Anaplan writes it: "2026-11-14T10:23:45.000+0000". */
export const threeDaysAgo = () =>
  new Date(Date.now() - 3 * 86_400_000).toISOString().replace("Z", "+0000");

export function preDraft(sim: SimOut): SimOut {
  const runs = sim.runs.map((r) => ({
    ...r,
    failures: r.failures.filter((f) => f !== "draft_refused"),
    code: r.code.map((c) => ({ ...c, draft: null })),
  }));
  const systems = sim.systems.map((s) =>
    s.id === "ana"
      ? {
          ...s,
          commit: threeDaysAgo(),
          sources: [
            ...(s.sources ?? []),
            {
              ref: "BS01.Total Liabilities",
              path: "IQ Revenue Plan/BS01/Total Liabilities",
              start_line: 1,
              text: LONG_FORMULA,
            },
            { ref: "BS01.Notes", path: "IQ Revenue Plan/BS01/Notes", start_line: 1, text: "" },
          ],
        }
      : s,
  );
  return { ...sim, runs, systems };
}
