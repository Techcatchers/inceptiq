import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/client";
import { HELD, JIRA, JIRA_TWO_SITES, PEOPLE } from "@/test/fixtures";
import type { Connection } from "./api";
import { capsFromManifest } from "./helpers";
import { CATALOG } from "./catalog";
import {
  advance,
  expire,
  nextExpiry,
  releasedEntry,
  heldRows,
  host,
  isTickets,
  matchLine,
  personMeta,
  projectKey,
  refusal,
  relativeRead,
  releaseOf,
  savedLine,
  scopeKeys,
  siteGroups,
  ticketCounts,
  withCatalogCaps,
} from "./tickets-helpers";

const jira = JIRA as Connection;
const NB = " ";

describe("tickets helpers", () => {
  it("knows a tickets plugin, a site's host and a project's key", () => {
    expect(isTickets("jira")).toBe(true);
    expect(isTickets("github")).toBe(false);
    expect(isTickets("unknown")).toBe(false);
    expect(host("https://kestrel.atlassian.net/")).toBe("kestrel.atlassian.net");
    expect(projectKey("c1d2/REQ")).toBe("REQ");
    expect(scopeKeys(jira)).toBe("REQ and DISP");
  });

  it("says a read relatively under two minutes, then by the clock", () => {
    const now = new Date("2026-11-15T11:02:30Z");
    expect(relativeRead("2026-11-15T11:02:10Z", now)).toBe(`20${NB}s ago`);
    expect(relativeRead("2026-11-15T11:02:40Z", now)).toBe(`0${NB}s ago`);
    expect(relativeRead("2026-11-15T10:41:00Z", now)).toMatch(/^\d\d:41$/);
  });

  it("groups projects by site, none recommended, in the sign-in's order", () => {
    const one = siteGroups(jira.resources ?? []);
    expect(one).toHaveLength(1);
    expect(one[0]).toMatchObject({ workspace: "kestrel.atlassian.net", recommended: false });
    expect(one[0]?.models).toHaveLength(3);
    const two = siteGroups((JIRA_TWO_SITES as Connection).resources ?? []);
    expect(two.map((g) => g.workspace)).toEqual([
      "kestrel.atlassian.net",
      "kestrel-sandbox.atlassian.net",
    ]);
    expect(two[1]?.recommended).toBe(false);
    expect(siteGroups([{ ref: "x/Y", name: "Y", attrs: {} }])[0]?.workspace).toBe("Other projects");
  });

  it("counts a project's issues and components, once read", () => {
    expect(ticketCounts({ status: "ok", issues: 142, components: 3 })).toBe(
      `142${NB}issues · 3${NB}components`,
    );
    expect(ticketCounts({ status: "ok", issues: 1, components: 1 })).toBe(
      `1${NB}issue · 1${NB}component`,
    );
    expect(ticketCounts({ status: "ok", issues: 5 })).toBe(`5${NB}issues`);
    expect(ticketCounts({ status: "queued" })).toBeNull();
    expect(ticketCounts(null)).toBeNull();
    expect(matchLine(12)).toBe("12 issues match today.");
    expect(matchLine(1)).toBe("1 issue matches today.");
  });

  it("passes on the vendor's words for a refused filter as they are, and nothing else", () => {
    const words = "Field 'statuss' does not exist or you do not have permission to view it";
    expect(refusal(new ApiError(422, words, "filter_refused"))).toBe(words);
    expect(refusal(new ApiError(422, "Not granted, or listed twice: ['x']"))).toBeNull();
    expect(refusal(new ApiError(409, "Reconnect it.", "reconnect_needed"))).toBeNull();
    expect(refusal(new Error("offline"))).toBeNull();
    expect(refusal(null)).toBeNull();
  });

  it("lists a person by their login, and says when saving replaces a link", () => {
    const lena = PEOPLE.find((p) => p.login === "lena.brandt");
    if (!lena) throw new Error("fixture");
    expect(personMeta(lena, "jira")).toBe("lena.brandt");
    expect(personMeta({ ...lena, identities: { jira: "other" } }, "jira")).toBe(
      "lena.brandt · linked to another Jira account",
    );
  });

  it("says who saved the filter and when", () => {
    const rule = jira.scope.intake;
    if (!rule) throw new Error("fixture");
    expect(savedLine(rule, PEOPLE)).toMatch(/^Saved by Sofia Lindqvist on 15 Nov at \d\d:41$/);
    expect(savedLine({ ...rule, saved_by: null }, PEOPLE)).toMatch(/^Saved on 15 Nov/);
    expect(savedLine({ filter: "x" }, PEOPLE)).toBeNull();
  });

  it("names an installed plugin's capabilities in the catalog's words, keeping Later", () => {
    const entry = CATALOG.find((e) => e.id === "jira");
    const caps = withCatalogCaps(capsFromManifest(["export_transactions"]), entry?.caps ?? null);
    expect(Object.fromEntries(caps.map((c) => [c.name, c.value]))).toEqual({
      Config: null,
      Transactions: "Issues",
      Probe: null,
      Webhooks: "Later",
      Writeback: "Later",
    });
    // A slot the manifest has but the catalog doesn't name stays "Yes"; no catalog, no change.
    expect(withCatalogCaps(capsFromManifest(["probe"]), entry?.caps ?? null)[2]?.value).toBe("Yes");
    expect(withCatalogCaps(capsFromManifest(["export_config"]), null)[0]?.value).toBe("Yes");
  });
});

describe("releasing a held issue", () => {
  const saved = releaseOf(
    { key: "REQ-9", reporter_name: "Lena B." },
    { person: "Lena Brandt", now: 1_000 },
  );

  it("starts releasing at the save", () => {
    expect(saved).toEqual({
      key: "REQ-9",
      reporter: "Lena B.",
      person: "Lena Brandt",
      savedAt: 1_000,
      state: "releasing",
      at: new Date(1_000).toISOString(),
    });
  });

  it("is released once the key leaves the held list with a CR, and says which", () => {
    const entry = { key: "REQ-9", cr_id: "CR-2000", at: "2026-11-15T11:02:00Z" };
    const next = advance(
      { "REQ-9": saved },
      { held: ["DISP-3"], now: 21_000, released: (k) => (k === entry.key ? entry : null) },
    );
    expect(next.releases["REQ-9"]?.state).toBe("left");
    expect(next.said).toBe("REQ-9 released: it's now CR-2000, Lena Brandt's request.");
  });

  it("is only no longer waiting when it leaves the list with no CR named", () => {
    const next = advance({ "REQ-9": saved }, { held: [], now: 21_000 });
    expect(next.releases["REQ-9"]?.state).toBe("left");
    expect(next.said).toBe("REQ-9 is no longer waiting.");
  });

  it("finds the API's released entry on any project, and expires a release on a timer", () => {
    const c = {
      ...jira,
      sync: {
        resources: {
          a: { status: "ok" as const },
          b: { status: "ok" as const, released: [{ key: "REQ-9", cr_id: "CR-2000", at: "t" }] },
        },
      },
    };
    expect(releasedEntry(c, "REQ-9")?.cr_id).toBe("CR-2000");
    expect(releasedEntry(c, "REQ-1")).toBeNull();
    expect(nextExpiry({ "REQ-9": saved })).toBe(61_000);
    expect(nextExpiry({})).toBeNull();
    expect(expire({ "REQ-9": saved }, 60_999)["REQ-9"]?.state).toBe("releasing");
    expect(expire({ "REQ-9": saved }, 61_000)["REQ-9"]?.state).toBe("stuck");
    expect(nextExpiry(expire({ "REQ-9": saved }, 61_000))).toBeNull();
  });

  it("keeps releasing while held, and is stuck 60 s after the save", () => {
    const early = advance({ "REQ-9": saved }, { held: ["REQ-9"], now: 50_000 });
    expect(early.releases["REQ-9"]?.state).toBe("releasing");
    expect(early.said).toBeNull();
    const late = advance({ "REQ-9": saved }, { held: ["REQ-9"], now: 61_000 });
    expect(late.releases["REQ-9"]?.state).toBe("stuck");
    // Settled releases don't move again.
    expect(advance(late.releases, { held: [], now: 99_000 }).releases["REQ-9"]?.state).toBe(
      "stuck",
    );
  });

  it("keeps a released row in its place and drops one that left otherwise", () => {
    const [req, disp] = HELD;
    if (!req || !disp) throw new Error("fixture");
    const fresh = { ...disp, key: "REQ-11" };
    expect(heldRows([], { held: HELD, released: [] })).toEqual(HELD);
    expect(heldRows(HELD, { held: [disp, fresh], released: ["REQ-9"] })).toEqual([
      req,
      disp,
      fresh,
    ]);
    expect(heldRows(HELD, { held: [disp], released: [] })).toEqual([disp]);
  });
});
