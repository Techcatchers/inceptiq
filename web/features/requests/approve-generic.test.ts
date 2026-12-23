// The API's approval refusals, verbatim, in plain words. The strings are the backend's:
// core/cr/approval.py L37-L46 (`_pinned`), L57-L60 (`_checked`), L103-L122 (`approve`), and
// core/cr/contract.py L119-L121 (`_refusals`) and L182 (`build`), joined with "; " by `_checked`.
import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/client";
import { againLine, footerWords, rerunsSimulation, refusalWords } from "./approve-generic";
import type { CrSimulation } from "@/features/simulate/schemas";
import type { Cr } from "./schemas";
import type { StageAction } from "./stage-schemas";

const CHANGED =
  "The simulation changed since you opened it. What's shown now is the current one: review it, then approve.";

const CASES: [number, string, string][] = [
  [
    403,
    "Only the requirement owner approves",
    "Only the requirement owner approves the behaviour.",
  ],
  [
    404,
    "Not every blocking decision is in",
    "Not every blocking decision is in yet. Answer them first.",
  ],
  [
    409,
    "PROTOLAB is still simulating",
    "PROTOLAB is still simulating. Approve once its run finishes.",
  ],
  [409, "The behaviour changed: review it again", CHANGED],
  [409, "SIM-0007 isn't CR-1061's simulation at its fingerprint", CHANGED],
  [
    409,
    "Review the current simulation, then approve",
    "Review the current simulation, then approve. It wasn't approved.",
  ],
  [
    409,
    "CR-1061 is approved_for_dev: approve it in business review",
    "This request isn't in business review any more, so its behaviour can't be approved now.",
  ],
  [
    409,
    "PROTOLAB asked D1: it needs an answer first; PROTOLAB asked D4: it needs an answer first",
    "PROTOLAB asked about D1 and D4, and it needs an answer first. Answer it on For you, then approve.",
  ],
  [
    409,
    "PROTOLAB asked repeat_min_orders: it needs an answer first",
    "PROTOLAB asked about a value nobody decided, and it needs an answer first. Answer it on For you, then approve.",
  ],
  [
    409,
    "PROTOLAB asked D1: it needs an answer first; PROTOLAB asked cap_cents: it needs an answer first; PROTOLAB asked rate_bp: it needs an answer first",
    "PROTOLAB asked about D1 and 2 values nobody decided, and it needs an answer first. Answer it on For you, then approve.",
  ],
  [
    409,
    "v1 is live at another fingerprint: supersede it first",
    "v1 is live at another fingerprint: supersede it first. It wasn't approved.",
  ],
];

describe("refusalWords", () => {
  it.each(CASES)("%i %s", (status, detail, words) => {
    expect(refusalWords(new ApiError(status, detail))).toBe(words);
  });

  it("never shows a param name for a guess with no question label", () => {
    const words = refusalWords(
      new ApiError(409, "PROTOLAB asked repeat_min_orders: it needs an answer first"),
    );
    expect(words).not.toContain("repeat_min_orders");
  });

  it("says what failed for anything that isn't the API's", () => {
    expect(refusalWords(new Error("Failed to fetch"))).toBe("Failed to fetch");
  });
});

describe("againLine", () => {
  const crWith = (detail: string | null) =>
    ({ owner: { display_name: "Sofia Lindqvist" }, stage: { detail } }) as unknown as Cr;

  it("says why, from the stage's detail, then what Approve does, for the owner and anyone else", () => {
    const cr = crWith("Finance was brought in, so contract v1 was superseded");
    expect(againLine(cr, true)).toBe(
      "Finance was brought in, so contract v1 was superseded. Approve again to build the next version.",
    );
    expect(againLine(cr, false)).toBe(
      "Finance was brought in, so contract v1 was superseded. Sofia Lindqvist approves it again to build the next version.",
    );
  });

  it("says no contract was built, to the owner, with no detail", () => {
    expect(againLine(crWith(null), true)).toBe(
      "No contract was built from your approval. Approve again to build the next version.",
    );
    expect(againLine(crWith(null), false)).toBe(
      "Sofia Lindqvist approves it again to build the next version.",
    );
  });
});

describe("the stale snapshot's Run again", () => {
  const withAction = (kind: StageAction["kind"]) =>
    ({
      stage: { action: { kind }, secondary: null },
      stale_baselines: [{ cr: "CR-1042" }],
    }) as unknown as Cr;

  it("is PROTOLAB's own action, never LOGIQ's Run again as written", () => {
    expect(rerunsSimulation(withAction("rerun_simulation"))).toBe(true);
    expect(rerunsSimulation(withAction("run_again"))).toBe(false); // even with stale baselines
    const beside = { stage: { action: { kind: "open" }, secondary: { kind: "rerun_simulation" } } };
    expect(rerunsSimulation(beside as unknown as Cr)).toBe(true); // Re-run beside Approve
  });
});

describe("footerWords while a stated rule waits", () => {
  it("waits for every department to approve the rules the requester stated", () => {
    const unapproved = [
      { label: "D6", department: { id: "s", name: "Sales Ops" } },
      { label: "D7", department: { id: "f", name: "Finance" } },
      { label: "D8", department: { id: "s", name: "Sales Ops" } },
    ];
    const cr = {
      archived: false,
      stale_baselines: [],
      unapproved,
      status: "in_business_review",
      fingerprint: "f".repeat(64),
      contract_version: null,
    } as unknown as Cr;
    const sim = { state: "ok", picks: [], asked: [], id: "SIM-0001" } as unknown as CrSimulation;
    const opts = { owner: true, stale: false, running: false };
    expect(footerWords(cr, sim, opts).why).toBe(
      "Approve waits for Sales Ops and Finance to approve D6, D7 and D8.",
    );
    expect(footerWords({ ...cr, unapproved: [] }, sim, opts).why).toBeNull();
  });
});
