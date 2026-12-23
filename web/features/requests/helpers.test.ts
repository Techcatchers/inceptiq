import { describe, expect, it } from "vitest";
import { d4 as fixtureD4, EXAMPLES, exampleById, PEOPLE_ON_CR } from "@/test/cr1042";
import { RUNS } from "@/test/cr1042-engine";
import { Example } from "./engine-schemas";
import {
  answerText,
  casesFrom,
  consequenceLine,
  creditLine,
  crHref,
  isDataTab,
  dealLine,
  deltaLine,
  eventText,
  factorLabel,
  factorList,
  firstName,
  flagLabel,
  floorName,
  formulaOf,
  groupPeople,
  names,
  readingsOf,
  shortFingerprint,
  sourcesOf,
  statusOf,
  tabFrom,
  TABS,
  unpricedLine,
  withThresholds,
} from "./helpers";
import { Question, type TimelineEvent } from "./schemas";

const d4 = (...args: Parameters<typeof fixtureD4>) => Question.parse(fixtureD4(...args));

const examples = EXAMPLES.map((e) => Example.parse(e));
const parsed = (id: string) => Example.parse(exampleById(id));

describe("the URL", () => {
  it("keeps the CR and its tab in the query string, landing on For you", () => {
    expect(crHref("CR-1042")).toBe("/requests/?cr=CR-1042&tab=foryou");
    expect(crHref("CR-1042", "simulate", { cases: "boundary" })).toBe(
      "/requests/?cr=CR-1042&tab=simulate&cases=boundary",
    );
    expect(tabFrom("risk")).toBe("risk");
    expect(tabFrom("nonsense")).toBe("foryou");
    expect(tabFrom(null)).toBe("foryou");
    expect(tabFrom("change")).toBe("simulate"); // the retired Change tab's old links
    expect(casesFrom("exception")).toBe("exception");
    expect(casesFrom(null)).toBe("normal");
  });
});

describe("the tabs", () => {
  it("gives every CR Simulate after Risk, whatever its change type", () => {
    expect(TABS.map((t) => t.label)).toEqual([
      "For you",
      "Conversation",
      "Impact",
      "People",
      "Risk",
      "Simulate",
      "Contract",
      "Timeline",
    ]);
  });
});

describe("words", () => {
  it("names statuses with a tone, and falls back for one it doesn't know", () => {
    expect(statusOf("awaiting_answers")).toEqual({ label: "Awaiting answers", tone: "waiting" });
    expect(statusOf("something_new")).toEqual({ label: "something new", tone: "idle" });
  });

  it("lists factors and people in a sentence", () => {
    expect(factorLabel("money")).toBe("Money at stake");
    expect(factorLabel("brand_new")).toBe("brand new");
    expect(factorList([])).toBe("");
    expect(factorList(["money"])).toBe("Money at stake");
    expect(factorList(["money", "people", "systems"])).toBe(
      "Money at stake, people affected and systems touched",
    );
    const p = (display_name: string) => ({ display_name });
    expect(names([])).toBe("nobody");
    expect(names([p("Lena Brandt")])).toBe("Lena Brandt");
    expect(names([p("Lena Brandt"), p("Aisha Karim")])).toBe("Lena Brandt and Aisha Karim");
    expect(names([p("A"), p("B"), p("C")])).toBe("A and 2 others");
    expect(firstName("Lena Brandt")).toBe("Lena");
  });

  it("says what each kind of event was", () => {
    const e = (over: Partial<TimelineEvent>): TimelineEvent => ({
      id: 1,
      type: "status_changed",
      at: "2026-11-13T09:00:00Z",
      actor: { kind: "agent", id: "agent:LOGIQ@0.1.0", name: "LOGIQ", role: null },
      reason: null,
      from_status: null,
      to_status: null,
      roles: null,
      department: null,
      person: null,
      question_label: null,
      version: null,
      ...over,
    });
    expect(eventText(e({ to_status: "awaiting_answers", reason: "D4" }))).toBe(
      "Awaiting answers: D4",
    );
    expect(eventText(e({}))).toBe("Status changed");
    expect(eventText(e({ type: "run_failed" }))).toBe("LOGIQ didn't finish");
    expect(eventText(e({ type: "reminded" }))).toBe("Reminder sent");
    expect(eventText(e({ type: "reroute_suggested", reason: " Tomás" }))).toBe(
      "Someone else suggested:  Tomás",
    );
    expect(eventText(e({ type: "finding", reason: "a gap" }))).toBe("Finding: a gap");
    expect(eventText(e({ type: "behaviour_approved" }))).toBe("Behaviour approved by LOGIQ");
    expect(eventText(e({ type: "message" }))).toBe("Message from LOGIQ");
    // ADR 0010 §7, ADR 0014: a department asked, in words, from the event's department and label.
    const asked = (name: string | null, label: string | null) =>
      eventText(
        e({
          type: "department_asked",
          department: name ? { id: "d", name } : null,
          question_label: label,
        }),
      );
    expect(asked("Finance", "D1")).toBe("LOGIQ asked Finance about D1");
    expect(asked(null, null)).toBe("LOGIQ asked a department");
    // ADR 0012 §8.6: the contract's events, in words, never a role's slug alone.
    const pactiq = { kind: "agent" as const, id: "agent:PACTIQ", name: "PACTIQ", role: null };
    const lena = { kind: "person" as const, id: "p", name: "Lena Brandt", role: null };
    expect(eventText(e({ type: "contract_built", actor: pactiq, version: 1 }))).toBe(
      "PACTIQ built contract v1",
    );
    const finance = { id: "d", name: "Finance" };
    expect(
      eventText(e({ type: "contract_signed", actor: lena, version: 2, department: finance })),
    ).toBe("Lena Brandt signed contract v2 for Finance");
    // An older event named a role, and isn't rewritten: it reads without one (ADR 0014 §1).
    expect(
      eventText(e({ type: "contract_signed", actor: lena, version: 2, roles: ["comp-owner"] })),
    ).toBe("Lena Brandt signed contract v2");
    expect(eventText(e({ type: "contract_signed", actor: lena }))).toBe(
      "Lena Brandt signed the contract",
    );
    expect(eventText(e({ type: "contract_superseded", version: 1 }))).toBe(
      "Contract v1 was replaced: the behaviour changed",
    );
    expect(
      eventText(e({ type: "conformance_run", version: 1, reason: "Checked v1: 2 pass, 1 fail" })),
    ).toBe("Checked v1: 2 pass, 1 fail");
    expect(eventText(e({ type: "conformance_run", version: 1 }))).toBe("Checks run on contract v1");
    // ADR 0012 §4: Keep and Remove, by the person who did them.
    expect(eventText(e({ type: "record_kept", actor: lena }))).toBe(
      "Lena Brandt kept a record as a scenario",
    );
    expect(eventText(e({ type: "record_removed", actor: lena }))).toBe(
      "Lena Brandt removed a kept record",
    );
  });
});

describe("answers and people", () => {
  it("reads the caller's answer as its option's text, or their own words", () => {
    const answer = {
      person: { id: "p", display_name: "Lena Brandt" },
      option_id: "cap",
      other_text: null,
      at: "2026-11-13T10:34:12Z",
      card_version: 3,
    };
    expect(answerText(d4(null))).toBeNull();
    expect(answerText(d4(answer))).toBe("A cap: no commission above 100% of quota");
    expect(answerText(d4({ ...answer, option_id: null, other_text: "Only above 110%" }))).toBe(
      "Only above 110%",
    );
    expect(answerText(d4({ ...answer, option_id: "gone" }))).toBeNull();
  });

  it("says what an option pays, as the engine worked it", () => {
    const option = d4(null).options[0];
    if (!option?.consequence) throw new Error("no consequence");
    expect(consequenceLine(option.consequence)).toBe(
      "BD-101 pays 8% × $252,500 + $100 above quota = $20,300.",
    );
  });

  it("names floors in words", () => {
    expect(floorName("financial_reporting")).toBe("Financial reporting");
    expect(floorName("new_floor")).toBe("New floor");
  });

  it("groups people into who signs, who else is involved, and who isn't", () => {
    const { signs, also, notInvolved } = groupPeople(PEOPLE_ON_CR);
    const who = (p: (typeof signs)[number]) => p.person?.display_name ?? p.department?.name;
    expect(signs.map(who)).toEqual(["Sofia Lindqvist", "Lena Brandt", "Tomás Ferreira"]);
    expect(also.map(who)).toEqual(["Marcus Delaney", "Aisha Karim", "Joel Mensah"]);
    expect(notInvolved.map(who)).toEqual(["IT"]);
  });
});

describe("the engine's figures, as text", () => {
  it("orders readings A–D across the examples they ran on", () => {
    expect(readingsOf(examples).map((r) => `${r.reading.id}:${r.example.id}`)).toEqual([
      "A:DL-4471",
      "B:DL-4471",
      "C:DL-4502",
      "D:DL-4471",
    ]);
  });

  it("describes a deal, its amendment and its credits", () => {
    expect(dealLine(parsed("DL-4471"))).toBe(
      "Deal DL-4471 closed on 12 Jan 2027 at $300,000 and was amended to $225,000 on 3 Feb 2027.",
    );
    expect(dealLine(parsed("DL-4502"))).toBe("Deal DL-4502 closed on 20 Jan 2027 at $300,000.");
    expect(creditLine(parsed("DL-4502"))).toBe(
      "Its customer has a $50,000 on-account credit (CM-2207).",
    );
    expect(creditLine(parsed("DL-4471"))).toBe("");
  });

  it("writes the formula from the engine's steps, the threshold clause from its signed effect", () => {
    const run = (example: string, variant: string) => {
      const payout = RUNS[example]?.[variant];
      if (!payout) throw new Error(`${example} ${variant}`);
      return Example.shape.readings.element.shape.payout.parse(payout);
    };
    expect(formulaOf(run("BD-101", "behaviour"))).toBe(
      "8% × $252,500 + $100 above quota = $20,300",
    );
    expect(formulaOf(run("BD-101", "cap"))).toBe("8% × $252,500 − $200 cap above quota = $20,000");
    expect(formulaOf(run("BD-101", "noThreshold"))).toBe("8% × $252,500 = $20,200");
    expect(formulaOf(run("DL-4471", "behaviour"))).toBe("8% × $225,000 = $18,000");
    // Exactly 100% of quota: the threshold step is there, but its effect is 0, so no clause.
    expect(run("BD-100", "behaviour").steps.find((s) => s.name === "threshold")?.effect_cents).toBe(
      0,
    );
    expect(formulaOf(run("BD-100", "behaviour"))).toBe("8% × $250,000 = $20,000");
    const c = readingsOf(examples).find((r) => r.reading.id === "C");
    if (!c) throw new Error("no reading C");
    expect(formulaOf(c.reading.payout)).toBe("8% × $250,000 = $20,000");
    expect(sourcesOf(c.reading.payout)).toEqual(["policy v2", "amount: DL-4502", "basis: CM-2207"]);
  });

  it("names flags, tries thresholds without touching the rest, and shortens fingerprints", () => {
    expect(flagLabel("amended_after_close")).toBe("amended after close");
    expect(deltaLine(600_000)).toBe("$6,000 more than today");
    expect(deltaLine(-400_000)).toBe("$4,000 less than today");
    expect(deltaLine(0)).toBe("Same as today");
    expect(unpricedLine([])).toBeNull();
    expect(unpricedLine(["D2"])).toBe(
      "Not priced yet: D2 was answered in words, and the engine has no rule for it",
    );
    expect(unpricedLine(["D2", "D3a", "D4"])).toBe(
      "Not priced yet: D2, D3a and D4 were answered in words, and the engine has no rule for them",
    );
    const rules = examples[0]?.readings[0]?.rules;
    if (!rules) throw new Error("no rules");
    expect(withThresholds(rules, 11_000, 20_000)).toEqual({
      ...rules,
      threshold_bp: 11_000,
      multiplier_bp: 20_000,
    });
    expect(shortFingerprint(`9f2c41e${"0".repeat(57)}`)).toBe("9f2c41e");
  });
});

describe("the tab widths", () => {
  it("gives Simulate the page's frame, and every other tab the 52rem measure", () => {
    expect(isDataTab("simulate")).toBe(true);
    expect(isDataTab("foryou")).toBe(false);
    expect(isDataTab("contract")).toBe(false);
  });
});
