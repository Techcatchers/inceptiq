// The bell's rules: the merge
// by CR, the number and the dot, and the trigger's name in its three states.
import { describe, expect, it } from "vitest";
import { d4, SOFIA } from "@/test/cr1042";
import type { S } from "@/test/fixtures";
import { noticeItem, replaced, started } from "@/test/notices";
import { InboxItem } from "@/features/requests/schemas";
import { NoticeItem } from "@/features/requests/notice-schemas";
import { bellBadge, bellGroups, bellName, feedState } from "./bell";

const question = (cr: string, id: string, askedAt: string) =>
  InboxItem.parse({
    can_answer: true,
    project_id: "prj_comp",
    cr_id: cr,
    cr_title: `${cr}'s title`,
    cr_text: "",
    raised_by: SOFIA,
    raised_at: askedAt,
    question: { ...d4(null), id, label: id, asked_at: askedAt },
  } satisfies S["InboxItem"]);

describe("bellGroups", () => {
  it("merges by CR, newest activity first, questions before notices", () => {
    const n = (at: string) => NoticeItem.parse(noticeItem({ ...replaced(), at }));
    const groups = bellGroups(
      [
        question("CR-1058", "D2", "2026-11-21T11:40:00Z"),
        question("CR-1063", "D1", "2026-11-21T10:02:00Z"),
        question("CR-1042", "D9", "2026-11-21T08:00:00Z"),
      ],
      [n("2026-11-21T11:20:00Z")],
    );
    expect(groups.map((g) => g.cr)).toEqual(["CR-1058", "CR-1042", "CR-1063"]);
    const mixed = groups[1];
    expect(mixed?.questions.map((q) => q.question.id)).toEqual(["D9"]);
    expect(mixed?.notices).toHaveLength(1);
    expect(mixed?.title).toBe("CR-1042's title");
  });

  it("a group of notices only has no questions to count", () => {
    const [only] = bellGroups([], [NoticeItem.parse(noticeItem(started()))]);
    expect(only?.questions).toEqual([]);
    expect(only?.title).toMatch(/^Pay 8% commission/);
  });
});

describe("the trigger", () => {
  it("counts questions only; a dot for an unseen notice only while nothing waits", () => {
    expect(bellBadge(0, 0)).toBeNull();
    expect(bellBadge(0, 1)).toBe("dot");
    expect(bellBadge(2, 1)).toBe(2);
  });

  it("names the dot, never colour alone", () => {
    expect(bellName("Comp plan FY27", 0, 0)).toBe("Updates in Comp plan FY27");
    expect(bellName("Comp plan FY27", 0, 1)).toBe("Updates in Comp plan FY27, 1 new notice");
    expect(bellName("Comp plan FY27", 2, 1)).toBe(
      "Updates in Comp plan FY27, 2 waiting, 1 new notice",
    );
    expect(bellName(null, 0, 3)).toBe("Updates, 3 new notices");
  });
});

it("feedState: the skeleton until both lists settle; a failed list instead of the empty state", () => {
  const failed = { inbox: null, notices: null };
  expect(feedState({ needsChoice: true, loading: true, groups: 0, failed })).toBe("choose");
  expect(feedState({ needsChoice: false, loading: true, groups: 2, failed })).toBe("loading");
  expect(feedState({ needsChoice: false, loading: false, groups: 2, failed })).toBe("list");
  expect(feedState({ needsChoice: false, loading: false, groups: 0, failed })).toBe("empty");
  expect(
    feedState({
      needsChoice: false,
      loading: false,
      groups: 0,
      failed: { inbox: null, notices: "Down" },
    }),
  ).toBe("failed");
});
