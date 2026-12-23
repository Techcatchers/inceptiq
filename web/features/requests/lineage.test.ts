import { describe, expect, it } from "vitest";
import {
  ARCHIVED_FOLLOW_UP,
  OPEN_FOLLOW_UP,
  REPLACED_PART,
  REPLACED_WHOLE,
  WITHDRAWN_FOLLOW_UP,
} from "@/test/change-this";
import { lineageNotice, replacedBy } from "./lineage";

const parent = (over: Partial<Parameters<typeof lineageNotice>[0]> = {}) => ({
  followed_by: [],
  replaced: null,
  ...over,
});

describe("lineageNotice: the parent's one banner", () => {
  it("shows nothing with no follow-up, or only one that's over", () => {
    expect(lineageNotice(parent())).toBeNull();
    expect(lineageNotice(parent({ followed_by: [WITHDRAWN_FOLLOW_UP] }))).toBeNull();
    const rejected = { ...OPEN_FOLLOW_UP, status: "rejected", open: false };
    expect(lineageNotice(parent({ followed_by: [rejected] }))).toBeNull();
  });

  it("says it's being changed while a follow-up is open, and paused once it's archived", () => {
    expect(lineageNotice(parent({ followed_by: [OPEN_FOLLOW_UP] }))).toEqual({
      kind: "changing",
      by: OPEN_FOLLOW_UP,
    });
    expect(lineageNotice(parent({ followed_by: [ARCHIVED_FOLLOW_UP] }))?.kind).toBe("paused");
  });

  it("takes the newest follow-up still open, past a withdrawn one", () => {
    const notice = lineageNotice(parent({ followed_by: [OPEN_FOLLOW_UP, WITHDRAWN_FOLLOW_UP] }));
    expect(notice).toEqual({ kind: "changing", by: OPEN_FOLLOW_UP });
  });

  it("puts a replacement first: in part, or whole", () => {
    const both = { followed_by: [OPEN_FOLLOW_UP] };
    expect(lineageNotice(parent({ ...both, replaced: REPLACED_PART }))?.kind).toBe("part");
    expect(lineageNotice(parent({ ...both, replaced: REPLACED_WHOLE }))?.kind).toBe("whole");
  });
});

describe("replacedBy", () => {
  it("groups the replaced systems by the contract now in force", () => {
    expect(replacedBy(REPLACED_WHOLE)).toEqual([
      { cr: "CR-1061", version: 1, labels: ["ERPNext", "IQ Comp Plan"] },
    ]);
  });
});
