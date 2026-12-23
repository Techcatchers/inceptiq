// QA for the Timeline's message folding: one person's messages inside a
// minute fold into one row, never across another event between them, and never between two
// people.
import { describe, expect, it } from "vitest";
import { ev, sofia, status, t } from "@/test/timeline-build";
import type { TimelineEvent } from "./schemas";
import { timelineRows, type TimelineRow } from "./timeline-rows";

const lena = { kind: "person" as const, id: "p-lena", name: "Lena Brandt", role: null };
const none = { steps: [], stages: [] };
const words = (rows: TimelineRow[]) => rows.flatMap((r) => (r.kind === "event" ? [r.text] : []));
const msg = (when: string, who: TimelineEvent["actor"] = sofia) => ev(["message", when], who);

describe("folding one person's messages", () => {
  it("folds messages from one person inside a minute", () => {
    const rows = timelineRows(
      [status(["24 10:00:00", "received"], sofia), msg("24 10:01:00"), msg("24 10:01:59")],
      none,
    );
    expect(words(rows)).toEqual([
      "2 messages from Sofia Lindqvist",
      "Sofia Lindqvist raised the request",
    ]);
  });

  it("never folds a minute or more apart", () => {
    const rows = timelineRows([msg("24 10:01:00"), msg("24 10:02:00")], none);
    expect(words(rows)).toEqual(["Message from Sofia Lindqvist", "Message from Sofia Lindqvist"]);
  });

  it("never folds between two people", () => {
    const rows = timelineRows(
      [msg("24 10:01:00"), msg("24 10:01:10", lena), msg("24 10:01:20")],
      none,
    );
    expect(words(rows)).toEqual([
      "Message from Sofia Lindqvist",
      "Message from Lena Brandt",
      "Message from Sofia Lindqvist",
    ]);
  });

  it("never folds across another event between them", () => {
    const between = ev(["reminded", "24 10:01:10"], lena, { question_label: "D6" });
    const rows = timelineRows([msg("24 10:01:00"), between, msg("24 10:01:20")], none);
    expect(words(rows)).toEqual([
      "Message from Sofia Lindqvist",
      "Lena Brandt sent a reminder about D6",
      "Message from Sofia Lindqvist",
    ]);
  });

  it("keeps the folded row at the first message's time", () => {
    const rows = timelineRows([msg("24 10:01:00"), msg("24 10:01:30")], none);
    const [row] = rows;
    expect(row?.at).toBe(t("24 10:01:00"));
  });
});
