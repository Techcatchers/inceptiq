import { describe, expect, it } from "vitest";
import { LENA, SOFIA } from "@/test/cr1042";
import { d4Routed } from "@/test/cr-routing-api";
import type { S } from "@/test/fixtures";
import {
  readingFigure,
  askedLine,
  assigneeWords,
  memberWords,
  signerWords,
  groupWaiting,
  inboxWords,
  mentionWords,
  notWaiting,
  stripWords,
  viewOf,
} from "./question-words";
import { Question } from "./schemas";

const SOFIA_LOGIN = "sofia.lindqvist";
const q = (routing: "proposal" | "asked" | "stated" | "decided", user = SOFIA_LOGIN): Question =>
  Question.parse(d4Routed({ user, routing }));
const PRIYA = { id: "per_priya", display_name: "Priya Shah" };
const AISHA = { id: "per_aisha", display_name: "Aisha Karim" };

describe("who a question is with, in plain words (ADR 0010 §6, ADR 0014 §3)", () => {
  it("knows the card's view from the status and who is looking", () => {
    expect(viewOf(q("proposal"), SOFIA.id, SOFIA.id)).toBe("proposal");
    expect(viewOf(q("asked"), SOFIA.id, SOFIA.id)).toBe("department");
    expect(viewOf(q("stated"), SOFIA.id, SOFIA.id)).toBe("stated");
    expect(viewOf(q("stated", "lena.brandt"), LENA.id, SOFIA.id)).toBe("approval");
    expect(viewOf(q("asked", "lena.brandt"), LENA.id, SOFIA.id)).toBe("holder");
    const own = { ...q("asked"), routed_to: [SOFIA], department: null };
    expect(viewOf(own, SOFIA.id, SOFIA.id)).toBe("own");
  });

  it("never makes a role slug the subject of Conversation's line", () => {
    expect(askedLine(q("proposal"), SOFIA.id, SOFIA)).toBe("asks you; needs Compensation");
    expect(askedLine(q("proposal"), LENA.id, SOFIA)).toBe("asks Sofia; needs Compensation");
    expect(askedLine(q("asked"), LENA.id, SOFIA)).toBe("asks you, for Compensation");
    expect(askedLine(q("asked"), SOFIA.id, SOFIA)).toBe(
      "asked Lena Brandt and 2 others · Compensation",
    );
    const nobody = { ...q("asked"), status: "routed", routed_to: [] };
    expect(askedLine(nobody, SOFIA.id, SOFIA)).toBe(
      "for Compensation; nobody in Compensation signs off yet",
    );
    const own = { ...q("asked"), routed_to: [SOFIA], department: null };
    expect(askedLine(own, SOFIA.id, SOFIA)).toBe("asks you");
  });

  it("groups the waiting list by person, oldest first, with approvals apart", () => {
    const row = (label: string, who: S["PersonRef"][], when: string | null): S["Asked"] => ({
      question_id: `Q-${label}`,
      label,
      text: `${label}?`,
      department: { id: "dep_compensation", name: "Compensation" },
      asked: who,
      asked_at: when,
      waiting_for: "answer",
    });
    const { groups, approvals } = groupWaiting([
      row("D1", [PRIYA], "2026-11-14T17:02:00Z"),
      row("D2", [AISHA], "2026-11-13T16:10:00Z"),
      row("D4", [PRIYA], "2026-11-14T16:00:00Z"),
      row("D6", [PRIYA, AISHA], "2026-11-14T18:00:00Z"),
      { ...row("D3", [PRIYA], "2026-11-14T17:41:00Z"), waiting_for: "approval" },
      { ...row("D5", [], null), waiting_for: "approval" },
    ]);
    expect(groups.map((g) => [g.key, g.questions.map((x) => x.label)])).toEqual([
      ["per_aisha", ["D2"]],
      ["per_priya", ["D1", "D4"]],
      ["per_priya,per_aisha", ["D6"]],
    ]);
    expect(groups[1]?.since).toBe("2026-11-14T16:00:00Z");
    expect(approvals.map((a) => a.label)).toEqual(["D3"]);
  });

  it("titles inbox cards with the card's words", () => {
    expect(inboxWords(q("stated", "lena.brandt"), LENA.id, SOFIA.id)).toEqual({
      title: "Approve Sofia's answer for Compensation",
      verb: "Review",
      needs: null,
      stated: { by: "Sofia", value: "An accelerator: 1.5× the rate above 100% of quota" },
    });
    expect(inboxWords(q("proposal"), SOFIA.id, SOFIA.id)).toMatchObject({
      title: "LOGIQ asks you",
      verb: "Open",
      needs: "Compensation",
    });
    expect(inboxWords(q("asked", "lena.brandt"), LENA.id, SOFIA.id).title).toBe(
      "LOGIQ asks you, for Compensation",
    );
  });

  it("words the strip where it only says something", () => {
    const asked = q("asked");
    expect(stripWords(asked, "department", { owner: SOFIA.id, approver: "Finance" })).toMatchObject(
      {
        icon: "clock",
        title: expect.stringMatching(
          /^Waiting on Lena, Tomás and Marcus since .*\. You can answer it yourself\.$/,
        ) as unknown,
        meta: expect.stringMatching(/If any of them answers first, theirs decides\.$/) as unknown,
      },
    );
    expect(
      stripWords(q("stated", "lena.brandt"), "approval", { owner: SOFIA.id, approver: "" }),
    ).toMatchObject({
      icon: { person: "Sofia Lindqvist" },
      title: "Sofia answered this for Compensation. Approve it, or choose another answer.",
    });
    expect(
      stripWords(q("proposal"), "proposal", { owner: SOFIA.id, approver: "Finance" })?.meta,
    ).toBe(
      "Your answer counts for this request now. Finance approves it once the request is clear, before the contract is final.",
    );
    expect(stripWords(asked, "holder", { owner: SOFIA.id, approver: "" })).toBeNull();
  });

  it("says who answered when Ask finds the question no longer waiting (a 409)", () => {
    expect(notWaiting(q("decided"), SOFIA.id)).toMatch(
      /^Lena Brandt answered D4 .*10:45, so it isn't waiting any more\.$/,
    );
    expect(notWaiting(q("proposal"), SOFIA.id)).toBe("D4 isn't waiting on you any more.");
  });

  it("words a reply's mention from what it asked, and of whom", () => {
    const questions = [q("asked")];
    expect(
      mentionWords(
        { department: { name: "Compensation" }, person: null, asked: ["D4"] },
        questions,
        SOFIA.id,
      ),
    ).toBe(" · asked Lena Brandt and 2 others D4");
    const none = { department: null, person: null, asked: [] };
    expect(mentionWords({ ...none, department: { name: "HR & Legal" } }, questions, SOFIA.id)).toBe(
      " · nothing was waiting on them, so HR & Legal was told",
    );
    expect(
      mentionWords({ ...none, person: { display_name: "Joel Mensah" } }, questions, SOFIA.id),
    ).toBe(" · nothing was waiting on them, so Joel Mensah was told");
    // An older reply named roles only.
    expect(mentionWords(none, questions, SOFIA.id)).toBe(
      " · nothing was waiting on them, so a department was told",
    );
  });

  it("knows a department's people's views: sign-off, assignee, and anyone else in it", () => {
    const signoff = { ...q("asked", "lena.brandt"), routed_to: [LENA], can_assign: true };
    expect(viewOf(signoff, LENA.id, SOFIA.id)).toBe("signer");
    const tomas = { id: "per_tomas.ferreira", display_name: "Tomás Ferreira" };
    expect(viewOf({ ...signoff, can_assign: false }, tomas.id, SOFIA.id)).toBe("member");
    expect(viewOf({ ...signoff, can_assign: false, assignee: tomas }, tomas.id, SOFIA.id)).toBe(
      "assignee",
    );
    // Until we know who's looking, it's theirs as the API sent it.
    expect(viewOf({ ...signoff, can_assign: false }, null, SOFIA.id)).toBe("holder");
  });

  it("words the strips for a department's people", () => {
    const d = q("asked");
    expect(signerWords(d, [{ display_name: "Tomás Ferreira" }])).toMatchObject({
      title: "Compensation's question. Answer it, or assign it to someone in Compensation.",
      meta: "Tomás Ferreira signs off for Compensation too; whoever answers first decides for Compensation.",
    });
    expect(signerWords(d, []).meta).toBe("Whoever answers it decides for Compensation.");
    expect(assigneeWords(d, "CR-1042").meta).toBe(
      "Answering D4 decides it for Compensation, and you can sign CR-1042 for Compensation at sign-off. One signature counts for Compensation.",
    );
    const signers = [{ display_name: "Lena Brandt" }, { display_name: "Priya Shah" }];
    expect(memberWords(d, signers).title).toBe(
      "Waiting for Compensation's sign-off: Lena Brandt or Priya Shah answers it, or assigns it to someone in Compensation.",
    );
    expect(memberWords({ ...d, assignee: { id: "t", display_name: "Tomás" } }, []).title).toBe(
      "Waiting for Tomás, who answers it for Compensation.",
    );
    expect(memberWords(d, []).title).toBe("Waiting for Compensation: nobody signs off for it yet.");
  });
});

describe("a close call's reading figures", () => {
  const usd = (scenario: string, output: string, figure: number) => ({
    scenario,
    output,
    figure,
    unit: "USD cents",
    to_be: true,
  });
  it("words a case where only today's figure differs as today's, never after the change", () => {
    expect(
      readingFigure({
        figure: 1_920_000,
        unit: "USD cents",
        cases: [
          usd("S3", "payout_cents", 1_920_000),
          { ...usd("S5", "payout_cents", 180_000), to_be: false },
        ],
        differ: 2,
        of: 8,
      }),
    ).toBe("2 of 8 cases change · Payout $19,200.00 on\u00a0S3 · today $1,800.00 on\u00a0S5");
  });
  it("counts the cases that change and names an output where it changes", () => {
    const line = readingFigure({
      figure: 1_920_000,
      unit: "USD cents",
      cases: [usd("S3", "payout_cents", 1_920_000), usd("S5", "payout_cents", -50_000)],
      differ: 2,
      of: 8,
    });
    expect(line).toBe("2 of 8 cases change · Payout $19,200.00 on\u00a0S3 · -$500.00 on\u00a0S5");
    expect(
      readingFigure({
        figure: 1,
        unit: null,
        cases: [usd("S3", "payout_cents", 100), usd("R2-02", "net_total_cents", 200)],
        differ: null,
        of: null,
      }),
    ).toBe("Payout $1.00 on\u00a0S3 · Net total $2.00 on\u00a0R2-02");
  });
  it("keeps the single figure on a row priced before the cases were sent", () => {
    expect(
      readingFigure({ figure: 1_920_000, unit: "USD cents", cases: [], differ: null, of: null }),
    ).toBe("$19,200.00 on the first case the runs differ on");
  });
});
