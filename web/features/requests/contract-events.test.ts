import { describe, expect, it } from "vitest";
import { routedText } from "./contract-events";
import type { TimelineEvent } from "./schemas";

const event = (over: Partial<TimelineEvent>): TimelineEvent => ({
  id: 1,
  type: "department_asked",
  at: "2026-11-16T10:00:00Z",
  actor: { kind: "person", id: "per_sofia", name: "Sofia Lindqvist", role: null },
  reason: null,
  from_status: null,
  to_status: null,
  roles: null,
  department: null,
  person: null,
  question_label: "D2",
  version: null,
  ...over,
});

describe("the Timeline's routing events (ADR 0010 §7, ADR 0014)", () => {
  it("says who was asked: a department, a person, or an older event's 'a department'", () => {
    expect(routedText(event({ department: { id: "d", name: "Finance" } }))).toBe(
      "Sofia Lindqvist asked Finance about D2",
    );
    expect(routedText(event({ person: { id: "p", display_name: "Lena Brandt" } }))).toBe(
      "Sofia Lindqvist asked Lena Brandt about D2",
    );
    expect(routedText(event({ roles: ["sales-ops-lead"] }))).toBe(
      "Sofia Lindqvist asked a department about D2",
    );
  });

  it("says who a question was assigned to, and nothing for other events", () => {
    const assigned = event({
      type: "question_assigned",
      actor: { kind: "person", id: "per_lena", name: "Lena Brandt", role: null },
      person: { id: "per_tomas", display_name: "Tomás Ferreira" },
    });
    expect(routedText(assigned)).toBe("Lena Brandt assigned D2 to Tomás Ferreira");
    expect(routedText(event({ type: "edited" }))).toBeNull();
  });
});
