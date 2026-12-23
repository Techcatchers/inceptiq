import { describe, expect, it } from "vitest";
import { impactOut, type ImpactView } from "@/test/cr1042-impact";
import { explorationCopy, logiqAt, systemRow } from "./exploration-copy";
import {
  answerBody,
  possessive,
  formatLines,
  isAuthorQuestion,
  lineSpan,
  ordinal,
  spokenLines,
  splitPath,
} from "./helpers";
import {
  actionOf,
  factsOf,
  landsIn,
  readCount,
  repoName,
  RETRY_POLLS,
  retryNote,
  retryState,
  signatureOf,
  stateOf,
  touchesOf,
  unreadable,
  viewOf,
} from "./impact";
import { Impact } from "./impact-schemas";

const impact = (view: ImpactView) => Impact.parse(impactOut(view));

describe("cited lines", () => {
  it("collapses consecutive lines into ranges and keeps separate runs apart", () => {
    expect(formatLines([58, 61, 62, 63, 64])).toEqual(["L58", "L61–L64"]);
    expect(formatLines([64, 61, 61, 62, 63, 58])).toEqual(["L58", "L61–L64"]);
    expect(formatLines([42])).toEqual(["L42"]);
    expect(formatLines([])).toEqual([]);
    expect(lineSpan(20, 41)).toBe("L20–L41");
    expect(lineSpan(301, 301)).toBe("L301");
  });

  it("says them for a screen reader", () => {
    expect(spokenLines([58])).toBe("line 58");
    expect(spokenLines([58, 61, 62, 63, 64])).toBe("lines 58, 61 to 64");
  });

  it("splits a path into its directory and file name", () => {
    expect(splitPath("erpnext/selling/commission/basis.py")).toEqual({
      dir: "erpnext/selling/commission/",
      base: "basis.py",
    });
    expect(splitPath("setup.py")).toEqual({ dir: "", base: "setup.py" });
  });

  it("writes ranks as English ordinals", () => {
    expect([1, 2, 3, 4, 11, 13, 21, 22].map(ordinal)).toEqual([
      "1st",
      "2nd",
      "3rd",
      "4th",
      "11th",
      "13th",
      "21st",
      "22nd",
    ]);
  });
});

describe("names", () => {
  it("take a possessive that reads right", () => {
    expect(possessive("Kestrel")).toBe("Kestrel's");
    expect(possessive("Kestrel Components")).toBe("Kestrel Components'");
  });
});

describe("the author question", () => {
  it("is known by its key", () => {
    expect(isAuthorQuestion("code.author_membership.4471")).toBe(true);
    expect(isAuthorQuestion("comp.quota.threshold")).toBe(false);
  });

  it("sends only a real option, or Other's words", () => {
    const q = { options: [{ id: "member:per_ola", text: "Yes", consequence: null }] };
    const other = { id: "__other", text: "  " };
    expect(answerBody(q as never, "member:per_ola", other)).toEqual({
      option_id: "member:per_ola",
    });
    expect(answerBody(q as never, "__member", other)).toBeNull();
    expect(answerBody(q as never, null, other)).toBeNull();
    expect(answerBody(q as never, "__other", other)).toBeNull();
    expect(answerBody(q as never, "__other", { ...other, text: " net " })).toEqual({
      other_text: "net",
    });
  });
});

describe("the Impact tab's views", () => {
  it.each([
    ["not_started", "not_started", null],
    ["nocode", "no_code", null],
    ["syncing", "syncing", null],
    ["reading", "reading", null],
    ["done", "done", "explore"], // no Linker result: read before it (CR-1060)
    ["syncfail", "partial", "explore"],
    ["blocked", "partial", "explore"],
    ["stale", "stale", "explore"],
    ["lqfail", "failed", "retry"],
    ["lqbad", "refused", null],
    ["linking", "linking", null],
    ["areas_reading", "reading", null],
    ["areas", "done", null],
    ["areas_failed", "failed", "retry"],
    ["not_linked", "not_linked", null],
    ["text_only", "text_only", null],
  ] as const)("%s is the %s view, with action %s", (fixture, view, action) => {
    expect(viewOf(impact(fixture))).toBe(view);
    expect(actionOf(impact(fixture))).toBe(action);
  });

  it("a failed stage that isn't LOGIQ's explores again", () => {
    const failed = { ...impact("done"), state: "failed" as const, reading: "not_run" as const };
    expect(viewOf(failed)).toBe("failed");
    expect(actionOf(failed)).toBe("explore");
  });

  it("lists the repos it couldn't read", () => {
    expect(unreadable(impact("blocked")).map((s) => s.object)).toEqual(["kestrel-co/comp-sync"]);
    expect(unreadable(impact("done"))).toEqual([]);
  });

  it("changes its signature when the stage moves", () => {
    expect(signatureOf(impact("lqfail"))).not.toBe(signatureOf(impact("reading")));
    expect(signatureOf(impact("done"))).toBe(signatureOf(impact("done")));
  });
});

describe("files and functions", () => {
  it("with notes, lands the files LOGIQ expects to change, by repo and rank", () => {
    expect(
      landsIn(impact("done")).map((f) => `${repoName(f.object)}:${splitPath(f.path).base}`),
    ).toEqual(["erpnext:basis.py", "erpnext:selling_controller.py", "comp-sync:export.py"]);
  });

  it("without notes claims nothing: every file holding a chosen function, by rank", () => {
    expect(landsIn(impact("reading"))).toHaveLength(5);
  });

  it("gives each function its state mark, or why it has none", () => {
    const [basis] = impact("done").files;
    const symbols = basis?.symbols ?? [];
    expect(symbols.map((s) => stateOf(s, "done"))).toEqual([
      "likely",
      "likely",
      "unlikely",
      "ranked",
    ]);
    const blank = { ...symbols[0], note: null } as never;
    expect(stateOf(blank, "running")).toBe("reading");
    expect(stateOf(blank, "failed")).toBe("not_read");
    expect(stateOf(blank, "unreadable")).toBe("not_read");
  });

  it("puts each touch under the file whose function it hops from", () => {
    const data = impact("done");
    const [basis, controller] = data.files;
    if (!basis || !controller) throw new Error("fixture");
    expect(
      touchesOf(basis, data.touches).map((t) => [t.label, t.touch.name, t.verb, t.via]),
    ).toEqual([
      ["Caller", "make_commission_entries", "calls", "policy_for"],
      ["Callee", "return_totals", "called by", "commission_basis"],
    ]);
    expect(touchesOf(controller, data.touches).map((t) => t.label)).toEqual(["Class", "Caller"]);
    // A planning model's formula references: the line item that reads it, and the one it reads.
    const [first] = data.touches;
    const via = basis.symbols[0]?.ref ?? null;
    if (!first) throw new Error("fixture");
    const hop = (kind: "reads" | "read_by") => ({
      ...first,
      why: [{ kind, via, terms: [], area: null }],
    });
    expect(
      touchesOf(basis, [hop("read_by"), hop("reads")]).map((t) => `${t.label}: ${t.verb} ${t.via}`),
    ).toEqual(["Reader: reads commission_basis", "Input: read by commission_basis"]);
  });

  it("says nothing for an unmeasured fact, and 'No tests' for none", () => {
    const [basis, controller, , returns, invoice] = impact("done").files;
    if (!basis || !controller || !returns || !invoice) throw new Error("fixture");
    expect(factsOf(basis)).toMatchObject({
      unknown: 1,
      tests: "No tests",
      fixes: "5 fix commits this year",
    });
    expect(factsOf(basis).author?.name).toBe("Ola Nwosu");
    expect(factsOf(controller)).toMatchObject({
      teams: ["@kestrel-co/erp-devs"],
      tests: "1 test file",
      fixes: "3 fix commits this year",
    });
    expect(factsOf(returns)).toMatchObject({ tests: null, fixes: null });
    expect(factsOf(invoice).fixes).toBe("0 fix commits this year");
  });

  it("counts what LOGIQ read", () => {
    expect(readCount(impact("done"))).toBe("9 functions in 5 files");
    expect(readCount(impact("syncfail"))).toBe("8 functions in 4 files");
  });
});

describe("a retry's wait", () => {
  const sent = { signature: "done|done", status: "in_business_review", at: 1_000 };

  it("waits until the stage moves, the CR's status changes, or RETRY_POLLS polls pass", () => {
    expect(retryState(null, sent)).toBe("none");
    expect(retryState(sent, { ...sent, at: 3_000 })).toBe("waiting");
    expect(retryState(sent, { ...sent, signature: "exploring|not_run" })).toBe("moved");
    expect(retryState(sent, { ...sent, status: "needs_clarification" })).toBe("status_changed");
    expect(retryState(sent, { ...sent, at: 1_000 + RETRY_POLLS * 2_000 })).toBe("waiting");
    expect(retryState(sent, { ...sent, at: 1_001 + RETRY_POLLS * 2_000 })).toBe("timed_out");
  });

  it("says why it gave up, and nothing while it waits or once it moved", () => {
    expect(retryNote("status_changed", "needs clarification")).toBe(
      "the request moved on to needs clarification, so it wasn't explored again.",
    );
    expect(retryNote("timed_out", "")).toBe(
      "the stage hadn't moved after 10 checks. Try again in a moment.",
    );
    for (const state of ["none", "waiting", "moved"] as const)
      expect(retryNote(state, "x")).toBeNull();
  });
});

describe("the exploration card's words", () => {
  const ctx = { crId: "CR-1042", errorKind: "explorer_timeout", missing: ["comp-sync"] };

  it("titles each view and pairs its label with a tone", () => {
    const titles = (
      ["syncing", "reading", "done", "syncfail", "stale", "lqfail", "lqbad"] as const
    ).map((v) => [
      explorationCopy(impact(v), ctx).title,
      explorationCopy(impact(v), ctx).label.text,
    ]);
    expect(titles).toEqual([
      ["Exploring the code", "Running"],
      ["LOGIQ is reading the code", "Running"],
      ["Code explored", "Done"],
      ["Explored without comp-sync", "Partial"],
      ["Explored, now stale", "Stale"],
      ["LOGIQ didn't finish reading", "Failed"],
      ["LOGIQ couldn't read the code", "Finding"],
    ]);
    expect(explorationCopy(impact("lqfail"), ctx).body).toContain(": the model call timed out.");
    expect(explorationCopy(impact("lqfail"), ctx).body).toContain(
      "Retry syncs and maps the code again, then LOGIQ reads it.",
    );
    expect(explorationCopy(impact("not_started"), ctx).title).toBe("Not explored yet");
    expect(explorationCopy(impact("nocode"), ctx).title).toBe("No code system is connected");
  });

  it("words a failed stage that isn't LOGIQ's", () => {
    const failed = { ...impact("done"), state: "failed" as const, reading: "not_run" as const };
    const copy = explorationCopy(failed, { ...ctx, errorKind: null });
    expect(copy.title).toBe("The exploration didn't finish");
    expect(copy.logiq.detail).toBe("Not run: the exploration stopped first");
  });

  it("gives LOGIQ's row a time only once it has an outcome", () => {
    const done = impact("done");
    expect(logiqAt(done, explorationCopy(done, ctx).logiq)).toBe(done.at);
    const syncing = impact("syncing");
    expect(logiqAt(syncing, explorationCopy(syncing, ctx).logiq)).toBeNull();
  });

  it("words each repo's state", () => {
    const rows = [
      ...impact("syncing").systems,
      ...impact("syncfail").systems,
      ...impact("blocked").systems.slice(1),
    ].map((s) => {
      const row = systemRow(s, impact("done"));
      return [row.tone, row.detail];
    });
    expect(rows).toEqual([
      ["running", "Syncing"],
      ["waiting", "Queued"],
      ["ok", "Explored at a91f0c2"],
      ["bad", "Sync failed: it didn't finish in time. Not explored."],
      ["blocked", "No access: the GitHub App no longer has this repo. Not explored."],
    ]);
  });

  it("says which repo moved on, from which commit to which (ADR 0008 §4)", () => {
    const stale = impact("stale");
    const [erp, sync] = stale.systems.map((s) => systemRow(s, stale));
    expect([erp?.status, erp?.detail]).toEqual([
      "Stale",
      "Stale: explored at a91f0c2; now at c03d7e1",
    ]);
    expect(sync?.status).toBe("Explored");
    expect(explorationCopy(stale, ctx).body).toMatch(
      /^erpnext has new commits since it was explored at a91f0c2\. Owners and tests/,
    );
    expect(explorationCopy({ ...stale, stale_repos: [] }, ctx).body).toMatch(
      /^A repo has moved on since this was explored\./,
    );
  });

  it("words why LOGIQ failed or was refused from the API's code, never its text", () => {
    const failed = explorationCopy(impact("lqfail"), ctx);
    expect(failed.body).toMatch(/^The run stopped: the model call timed out\./);
    expect(failed.logiq.detail).toBe("Didn't finish: the model call timed out");
    const refused = explorationCopy(impact("lqbad"), ctx);
    expect(refused.body).toMatch(/^Its reply didn't hold up against the functions it was given/);
    expect(refused.logiq.detail).toBe("Reply refused twice: recorded as a finding");
    const cancelled = explorationCopy({ ...impact("lqbad"), reading_reason: "cancelled" }, ctx);
    expect(cancelled.logiq.detail).toBe("Refused: the run was cancelled");
    // No code from the API: the CR's run's own error kind, as before.
    const old = explorationCopy({ ...impact("lqfail"), reading_reason: null }, ctx);
    expect(old.body).toMatch(/^The run stopped \(explorer timeout\)\./);
  });

  it("names an expired model sign-in, from the reason or the stage's own kind", () => {
    const failed = explorationCopy({ ...impact("lqfail"), reading_reason: "model_auth" }, ctx);
    expect(failed.body).toMatch(/^The run stopped: INCEPTIQ's sign-in to its AI models/);
    const stage = { ...impact("done"), state: "failed" as const, reading: "not_run" as const };
    const copy = explorationCopy(stage, { ...ctx, errorKind: "model_auth" });
    expect(copy.body).toContain(": INCEPTIQ's sign-in to its AI models has expired or was refused");
  });
});
