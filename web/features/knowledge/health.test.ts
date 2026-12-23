import { describe, expect, it } from "vitest";
import { KB_SOURCES } from "@/test/kb-fixtures";
import {
  busy,
  hasProblem,
  lastRead,
  problemsFirst,
  purgeQuestion,
  resourceStatus,
  sourceChecks,
  sourceStatus,
} from "./health";
import { SourcesSchema, type KbResource, type KbSource } from "./schemas";

// Through the schema, as the page reads them.
const [KB_GITHUB, KB_ANAPLAN] = SourcesSchema.parse(KB_SOURCES).sources as [KbSource, KbSource];

const [ERPNEXT] = KB_GITHUB.resources as [KbResource, KbResource];
const [COMP, Q3] = KB_ANAPLAN.resources as [KbResource, KbResource];
const r = (over: Partial<KbResource>): KbResource => ({ ...ERPNEXT, ...over });

describe("a resource's status", () => {
  it("is Read, quietly, never Up to date", () => {
    expect(resourceStatus(ERPNEXT)).toEqual({ tone: "ok", label: "Read", quiet: true });
  });

  it("says each stored state", () => {
    expect(resourceStatus(Q3)).toEqual({ tone: "blocked", label: "Refused" });
    expect(resourceStatus(r({ status: "failed", reason: "timed_out" }))).toEqual({
      tone: "bad",
      label: "Failed",
    });
    expect(resourceStatus(r({ missing: true })).label).toBe("Access removed");
    expect(resourceStatus(r({ status: "running" })).label).toBe("Reading…");
    expect(resourceStatus(r({ status: "queued" })).label).toBe("Queued");
    expect(resourceStatus(r({ status: null, synced_at: null }))).toEqual({
      tone: "waiting",
      label: "Not read yet",
    });
    expect(resourceStatus(r({ reason: "schema_changed" })).label).toBe("Needs reading again");
  });
});

describe("a source's status", () => {
  it("is Healthy, or counts what needs attention", () => {
    expect(sourceStatus(KB_GITHUB)).toEqual({ tone: "ok", label: "Healthy" });
    expect(sourceStatus(KB_ANAPLAN)).toEqual({ tone: "warn", label: "1 needs attention" });
  });

  it("says a reconnect, a read under way, or nothing read yet", () => {
    const c = KB_GITHUB.connection;
    expect(
      sourceStatus({ ...KB_GITHUB, connection: { ...c, health: "needs_reconnect" } }).label,
    ).toBe("Needs a reconnect");
    expect(sourceStatus({ ...KB_GITHUB, resources: [r({ status: "running" })] }).label).toBe(
      "Reading…",
    );
    expect(
      sourceStatus({ ...KB_GITHUB, resources: [r({ status: null, synced_at: null })] }).label,
    ).toBe("Not read yet");
  });

  it("polls while a read is queued or running", () => {
    expect(busy([KB_GITHUB])).toBe(false);
    expect(busy([{ ...KB_GITHUB, resources: [r({ status: "queued" })] }])).toBe(true);
    expect(busy(undefined)).toBe(false);
  });

  it("lists problems first and finds the newest read", () => {
    expect(problemsFirst([COMP, Q3]).map((x) => x.name)).toEqual(["Q3 Forecast", "IQ Comp Plan"]);
    expect(hasProblem(COMP)).toBe(false);
    expect(
      lastRead([
        r({ synced_at: "2026-11-01T00:00:00Z" }),
        r({ synced_at: "2026-11-02T00:00:00Z" }),
      ]),
    ).toBe("2026-11-02T00:00:00Z");
    expect(lastRead([r({ synced_at: null })])).toBeNull();
  });
});

describe("Index checks and Purge", () => {
  it("sums code's checks, and names one indexer once", () => {
    expect(sourceChecks(KB_GITHUB.resources)).toMatchObject({
      nameOnly: 7949,
      crossLanguage: 12160,
      refs: null,
      embeddings: null,
      indexers: ["codegraph@1.2.0"],
    });
  });

  it("words planning's references and embeddings", () => {
    const checks = sourceChecks(KB_ANAPLAN.resources);
    expect(checks.refs).toBe(
      "3,192 resolved · 112 found only by our parser · 234 reported only by the system · 146 unresolved",
    );
    expect(checks.embeddings).toEqual({ embeddable: 1800, embedded: 1799 });
    expect(checks.nameOnly).toBeNull();
  });

  it("asks Purge's question for one unreadable object, or out-of-scope ones", () => {
    const nouns = { one: "repo", many: "repos" };
    expect(purgeQuestion(KB_ANAPLAN.stale, nouns)).toBe("Purge m_q3's 412 entries?");
    const out = (object: string, nodes: number) =>
      ({ object, why: "out_of_scope", nodes, edges: 0, chunks: 0, read_at: null }) as const;
    expect(purgeQuestion([out("a", 3000), out("b", 104)], nouns)).toBe(
      "Purge 2 repos left out of the scope: 3,104 entries?",
    );
  });
});
