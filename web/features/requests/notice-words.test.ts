// The follow-up notices' words, for every variant:
// started, archived, part, whole, left out, the requester with changes, approved alone.
import { describe, expect, it } from "vitest";
import { ARCHIVED, FOR_REQUESTER, replaced, started, WHOLE } from "@/test/notices";
import {
  changedFact,
  keptFact,
  leftOutFact,
  noticeMeta,
  noticeOpen,
  noticeTitle,
  quoted,
  replacedLead,
  sameFact,
  whoSigns,
} from "./notice-words";

describe("a started notice", () => {
  it("says who is changing your request, and where", () => {
    expect(noticeTitle(started())).toBe("Mei Chen is changing your request in CR-1061");
    expect(noticeOpen(started())).toBe("Open CR-1061");
    expect(noticeMeta(started())).toEqual({
      text: "Contract v2 stays in force until CR-1061's is approved",
      archivedAt: null,
    });
  });

  it("says who signs it, naming the parent's signers, and leaves them out when it was approved alone", () => {
    expect(whoSigns(started())).toBe(
      "Mei Chen approves its behaviour, and the departments it involves sign it. If it changes a scenario Finance or Sales Operations signed here, they sign it too.",
    );
    expect(whoSigns(started({}, []))).toBe(
      "Mei Chen approves its behaviour, and the departments it involves sign it.",
    );
  });

  it("archived, says the change is paused, with when if the API knows it", () => {
    expect(noticeMeta(ARCHIVED)).toEqual({
      text: "the change is paused",
      archivedAt: ARCHIVED.follow_up.archived_at,
    });
    expect(noticeMeta(started({ archived: true }))).toEqual({
      text: "Archived · the change is paused",
      archivedAt: null,
    });
  });
});

describe("a replaced notice", () => {
  it("for a signer of a department not brought in: nothing it signed changes", () => {
    const card = replaced();
    expect(noticeTitle(card)).toBe("CR-1061 changes nothing Sales Operations signed");
    expect(noticeOpen(card)).toBe("Open CR-1061's contract v1");
    expect(replacedLead(card)).toEqual({
      before: "Mei Chen's ",
      after:
        ", “Pay 10% instead of 8% on deals over $500,000”, was approved for development. Its contract v1 replaces contract v2 for ERPNext.",
    });
    expect(sameFact(card)).toEqual({
      strong: "All 9 scenarios you signed for ERPNext stay the same.",
      rest: "CR-1061's contract re-asserts them with the same figures, so Sales Operations wasn't asked to sign it.",
    });
    expect(keptFact(card)).toBe(
      "IQ Comp Plan is still checked against contract v2, which stays as you signed it.",
    );
    expect(changedFact(card)).toBeNull();
    expect(noticeMeta(card).text).toBe("ERPNext is checked against CR-1061's contract now");
  });

  it("a tagged person who signed reads “you”", () => {
    const card = replaced({ signed_for: null });
    expect(noticeTitle(card)).toBe("CR-1061 changes nothing you signed");
    expect(sameFact(card)?.rest).toMatch(/, so you weren't asked to sign it\.$/);
  });

  it("whole, with a scenario left out and why", () => {
    expect(replacedLead(WHOLE).after).toMatch(
      /Its contract v1 replaces this whole contract, for ERPNext and IQ Comp Plan\.$/,
    );
    expect(sameFact(WHOLE)?.strong).toBe("8 of the 9 scenarios you signed stay the same.");
    expect(keptFact(WHOLE)).toBeNull();
    const [left] = WHOLE.left_out;
    if (!left) throw new Error("no left out");
    expect(leftOutFact(left, "CR-1061")).toEqual({
      strong: "S9, “Credit posted on the payout date”, isn't checked any more.",
      before: "CR-1061's record has no ",
      field: "credit_posted_on",
      after: ", so the case can't run against it. CR-1061's contract names it as left out.",
    });
    expect(noticeMeta(WHOLE).text).toBe(
      "CR-1061's contract replaces contract v2 · 1 scenario left out",
    );
  });

  it("words each left-out reason, reusing Simulate's", () => {
    const out = (reason: "outputs_gone" | "no_record" | "cap", title: string | null = "T") =>
      leftOutFact({ signed_id: "S3", title, reason, field: null }, "CR-1061").before;
    expect(out("outputs_gone")).toBe(
      "It shares no output with CR-1061's change. CR-1061's contract names it as left out.",
    );
    expect(out("no_record")).toMatch(/^Its record wasn't stored with the signed simulation/);
    expect(out("cap")).toMatch(/^A simulation runs at most 20 signed scenarios again/);
    expect(
      leftOutFact({ signed_id: "S3", title: null, reason: "cap", field: null }, "CR-1061").strong,
    ).toBe("S3 isn't checked any more.");
  });

  it("for the requester: what she approved, the follow-up's own cases, and what changed", () => {
    expect(noticeTitle(FOR_REQUESTER)).toBe("CR-1061 changes nothing you approved");
    expect(sameFact(FOR_REQUESTER)).toEqual({
      strong: "All 9 scenarios you approved for ERPNext stay the same.",
      rest: "CR-1061's contract re-asserts them with the same figures, and adds 3 of its own.",
    });
    expect(keptFact(FOR_REQUESTER)).toBe(
      "IQ Comp Plan is still checked against contract v2, which stays as it was signed.",
    );
    const changed = { ...FOR_REQUESTER, same: 7, changed: ["S2", "S5"] };
    expect(noticeTitle(changed)).toBe("CR-1061 changes 2 scenarios you approved");
    expect(sameFact(changed)?.strong).toBe(
      "7 of the 9 scenarios you approved for ERPNext stay the same.",
    );
    expect(changedFact(changed)).toBe("S2 and S5 change: see them on CR-1061's contract.");
    expect(changedFact({ ...changed, changed: ["S2"] })).toBe(
      "S2 changes: see it on CR-1061's contract.",
    );
  });

  it("has no Check fact when nothing stayed the same, and a singular one for one", () => {
    expect(sameFact(replaced({ same: 0 }))).toBeNull();
    expect(sameFact(replaced({ same: 1 }))?.strong).toBe(
      "The scenario you signed for ERPNext stays the same.",
    );
  });
});

it("quotes a title inside a sentence without its full stop", () => {
  expect(quoted("Pay 10% on deals over $500,000.")).toBe("Pay 10% on deals over $500,000");
  expect(quoted("No stop")).toBe("No stop");
});
