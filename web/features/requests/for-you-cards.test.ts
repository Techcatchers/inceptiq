// ADR 0012 §8.6: For you leaves out the cards it can't draw yet, and keeps every other in order.
import { describe, expect, it } from "vitest";
import { started, replaced } from "@/test/notices";
import { cardKey, nothingAsked, shownCards } from "./for-you-cards";
import type { Card } from "./schemas";

const FINANCE = { id: "dep_finance", name: "Finance" };
const sign: Card = {
  kind: "sign",
  version: 1,
  fingerprint: "9f".repeat(32),
  departments: [FINANCE],
  as_person: false,
};
const contract: Card = {
  kind: "contract",
  version: 1,
  status: "in_sign_off",
  signed: 1,
  signers: 2,
  my_signature: null,
  signed_at: null,
};
const unsigned = [{ version: 1, department: FINANCE, person: null, people: [] }];
const asked = {
  question_id: "Q-1",
  label: "D1",
  text: "Credits after the payout?",
  department: { id: "dep_compensation", name: "Compensation" },
  asked: [],
  asked_at: null,
  waiting_for: "answer" as const,
};
const signaturesOnly: Card = { kind: "waiting", answered: 2, total: 2, open: [], unsigned };
const waiting: Card = { kind: "waiting", answered: 1, total: 2, open: [asked], unsigned };
const nothing: Card = { kind: "nothing" };

describe("shownCards", () => {
  it("drops the Sign and contract cards and a waiting card with only signatures", () => {
    expect(shownCards([sign, signaturesOnly, waiting, contract, nothing])).toEqual([
      waiting,
      nothing,
    ]);
  });

  it("leaves nothing when only those wait, so the tab says nothing waits", () => {
    expect(shownCards([sign, contract, signaturesOnly])).toEqual([]);
  });
});

describe("with follow-up notices", () => {
  const decided = { kind: "nothing" } as const;
  it("nothing asks the reader anything when only notices and decisions show", () => {
    expect(nothingAsked([replaced(), decided])).toBe(true);
    expect(nothingAsked([decided])).toBe(false); // only with a notice
    const failed = {
      kind: "run_failed",
      error_kind: "timeout",
      at: "2026-11-21T10:00:00Z",
    } as const;
    expect(nothingAsked([started(), failed])).toBe(false);
  });

  it("keys a notice by its ID", () => {
    expect(cardKey(started(), 0)).toBe("501");
    expect(cardKey(decided, 3)).toBe("3");
  });
});
