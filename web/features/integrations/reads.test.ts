import { describe, expect, it } from "vitest";
import { CONNECTION } from "@/test/fixtures";
import type { Connection } from "./api";
import { failures, markQueued, reading, sentence } from "./reads";

const github = (resources: Connection["sync"]["resources"]): Connection => ({
  ...(CONNECTION as Connection),
  sync: { resources },
});
const failed = (error: string | null, finished_at: string) => ({
  status: "failed" as const,
  error,
  finished_at,
});

describe("background reads", () => {
  it("says each distinct reason once, with the repos it applies to, and the last try", () => {
    const c = github({
      "kestrel-co/comp-sync": failed("timed out", "2026-11-14T15:01:00Z"),
      "kestrel-co/erpnext": failed(
        "rate limited: try again in a few minutes",
        "2026-11-14T15:05:00Z",
      ),
    });
    expect(failures(c)).toMatchObject({
      title: "2 of 2 repos couldn't be read",
      reasons: [
        { text: "Timed out.", names: ["kestrel-co/comp-sync"] },
        { text: "Rate limited: try again in a few minutes.", names: ["kestrel-co/erpnext"] },
      ],
      at: "2026-11-14T15:05:00Z",
    });
    expect(failures(github({}))).toBeNull();
  });

  it("falls back to a plain reason, and keeps a sentence's own stop", () => {
    const c = github({ "kestrel-co/erpnext": failed(null, "2026-11-14T15:05:00Z") });
    expect(failures(c)?.reasons[0]?.text).toBe("The read failed.");
    expect(sentence("done.")).toBe("Done.");
  });

  it("is reading while anything is queued or running, and Try again marks them queued", () => {
    const c = github({ "kestrel-co/erpnext": failed("timed out", "2026-11-14T15:05:00Z") });
    expect(reading([c])).toBe(false);
    const next = markQueued({ rows: [c], stale: [] }, c.id, ["kestrel-co/erpnext"]);
    expect(next.rows[0]?.sync.resources["kestrel-co/erpnext"]).toMatchObject({
      status: "queued",
      error: null,
    });
    expect(reading(next.rows)).toBe(true);
  });
});
