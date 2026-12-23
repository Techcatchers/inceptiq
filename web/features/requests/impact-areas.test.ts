// ADR 0016's pure logic for Impact (the approved impact-areas design): areas resolved
// through files, the request's own words outside them, the rollup and size lines (words only: every
// count is the server's), and the Linker's row.
import { describe, expect, it } from "vitest";
import { impactOut, type ImpactView } from "@/test/cr1042-impact";
import { SIZE } from "@/test/cr1042-areas";
import { linkRow } from "./exploration-copy";
import {
  areaNote,
  areaRows,
  matchedBy,
  noWordsMatched,
  rollupLine,
  sizedFiles,
  sizeLead,
  viewOf,
  wordHits,
} from "./impact";
import { Impact, type Area } from "./impact-schemas";

const impact = (view: ImpactView) => Impact.parse(impactOut(view));
const area = (state: Area["state"]): Area => ({
  n: 0,
  label: state,
  why: "",
  state,
  files: [],
  functions: [],
  kinds: ["code"],
  line_items: [],
});
const names = (rows: ReturnType<typeof areaRows>[number]["files"]) =>
  rows.map((f) => [f.file.path.split("/").at(-1), f.symbols.map((s) => s.name)]);

describe("areas", () => {
  it("groups each area's functions by file, in the area's order, and shows a file in two areas in both", () => {
    const [paid, policy, , credits] = areaRows(impact("areas"));
    expect(names(paid?.files ?? [])).toEqual([
      ["basis.py", ["commission_basis"]],
      ["selling_controller.py", ["SellingController.calculate_commission"]],
    ]);
    // basis.py again, with only this area's functions, in the area's order.
    expect(names(policy?.files ?? [])).toEqual([["basis.py", ["policy_for", "quarter_of"]]]);
    expect(credits?.area.state).toBe("unlikely");
  });

  it("drops a file or ref the snapshot doesn't hold", () => {
    const data = impact("areas");
    const [first] = data.areas;
    if (!first) throw new Error("fixture");
    const odd = {
      ...first,
      files: [...first.files, { object: "x/y", path: "gone.py" }],
      functions: ["nope", ...first.functions],
    };
    expect(names(areaRows({ ...data, areas: [odd] })[0]?.files ?? [])).toHaveLength(2);
  });

  it("leads with the note that set the state, or the Linker's why before one does", () => {
    const [paid, , , credits] = areaRows(impact("areas"));
    if (!paid || !credits) throw new Error("fixture");
    expect(areaNote(paid.area, paid.files)).toMatch(/^Nets only credit notes/);
    expect(areaNote(credits.area, credits.files)).toMatch(/^Builds the credit note/);
    const [reading] = areaRows(impact("areas_reading"));
    if (!reading) throw new Error("fixture");
    expect(areaNote(reading.area, reading.files)).toBe(
      "The commission basis decides which amounts count.",
    );
  });

  it("sums the server's states in one line, with each plural, leaving out what wasn't read", () => {
    expect(rollupLine(impact("areas").areas)).toBe("3 areas likely change and 1 doesn't change.");
    expect(rollupLine(["likely", "unclear", "unlikely"].map((s) => area(s as Area["state"])))).toBe(
      "1 area likely changes, 1 is unclear and 1 doesn't change.",
    );
    expect(rollupLine([area("unclear"), area("unclear"), area("unlikely"), area("unlikely")])).toBe(
      "2 areas are unclear and 2 don't change.",
    );
    expect(rollupLine([area("unlikely"), area("not_read")])).toBe("1 area doesn't change.");
    expect(rollupLine([area("not_read")])).toBeNull();
  });
});

describe("the request's own words outside the areas", () => {
  it("lists text hits in no area, by repo then rank; a hit fused into an area isn't one", () => {
    const hits = wordHits(impact("areas")).map((h) => h.symbols[0]?.name);
    expect(hits).toEqual([
      "SellingController.calculate_contribution",
      "SalesInvoice.on_submit",
      "make_commission_entries",
      "_legacy_basis",
    ]);
    expect(hits).not.toContain("commission_basis"); // a text hit and a concept: in its area
    expect(wordHits(impact("no_words"))).toEqual([]);
  });

  it("splits why a function matched into the Linker's words and the request's", () => {
    const [basis] = impact("areas").files;
    expect(matchedBy(basis?.symbols[0]?.why ?? [])).toEqual({
      meaning: ["basis", "net"],
      words: ["commission"],
    });
  });

  it("knows when none of the request's words hit the code", () => {
    expect(noWordsMatched(impact("areas"))).toBe(false);
    expect(noWordsMatched(impact("no_words"))).toBe(true);
  });
});

describe("how much of a change", () => {
  it("words the server's counts", () => {
    expect(sizeLead(SIZE)).toBe(
      "6 functions in 3 files across 2 repos, called from 3 places outside them.",
    );
    const one = { ...SIZE, commits: { a: "453686c" } };
    expect(
      sizeLead({ ...one, functions: 3, files: 1, call_sites: 2, call_sites_in_tests: 2 }),
    ).toBe("3 functions in 1 file, called from 2 places, both of them tests.");
    expect(sizeLead({ ...one, call_sites: 4, call_sites_in_tests: 4 })).toMatch(
      /all of them tests\.$/,
    );
    expect(sizeLead({ ...one, call_sites: 3, call_sites_in_tests: 1 })).toMatch(
      /, 1 of them a test\.$/,
    );
    expect(sizeLead({ ...one, functions: 3, files: 1, call_sites: 0 })).toBe(
      "3 functions in 1 file, and nothing outside them calls them.",
    );
    expect(sizeLead({ ...one, functions: 1, files: 1, call_sites: 0 })).toBe(
      "1 function in 1 file, and nothing outside it calls it.",
    );
  });

  it("names the files it counts, from the snapshot", () => {
    expect(sizedFiles(impact("areas")).map((f) => f.path.split("/").at(-1))).toEqual([
      "basis.py",
      "selling_controller.py",
      "export.py",
    ]);
  });
});

describe("the Linker's row", () => {
  it.each([
    ["syncing", "Waiting", "Waiting: links once the syncs finish"],
    ["linking", "Running", "Linking your words to the code"],
    ["areas", "Done", "Linked 4 areas, searching with your words and 7 of the code's: "],
    [
      "no_words",
      "Done",
      "Linked 4 areas. None of your words is in the code, so it searched with the code's own: ",
    ],
    [
      "not_linked",
      "Done",
      "Linked 1 area: How customer credits are recorded. LOGIQ read it as no change",
    ],
    [
      "text_only",
      "Finding",
      "Couldn't link your words to the code, so it searched with them as written",
    ],
  ] as const)("in %s says %s: %s", (view, status, lead) => {
    expect(linkRow(impact(view))).toMatchObject({ status, lead });
  });

  it("isn't there on a snapshot from before the Linker", () => {
    expect(linkRow(impact("done"))).toBeNull();
    expect(viewOf(impact("done"))).toBe("done");
  });

  it("names the code's words it kept, across repos", () => {
    expect(linkRow(impact("areas"))?.terms).toEqual([
      "basis",
      "net",
      "policy",
      "posting",
      "return",
      "quarter",
      "payout",
    ]);
  });
});
