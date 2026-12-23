import { describe, expect, it } from "vitest";
import { namesOf, raisedByOptions, showsRaisedBy, waitingOptions } from "./list-filters";
import { listHref, listQuery, listStateFrom, onTab, type ListState } from "./list-state";
import { clearLabel, emptyOf, statusOf } from "./list-words";

const DEPT = "department:7d1e5f3a-2b4c-4d6e-8f90-a1b2c3d4e5f6";
const PERSON = "0b9c8d7e-6f5a-4b3c-9d2e-1f0a9b8c7d6e";
const at = (query: string) => listStateFrom(new URLSearchParams(query));
const BASE: ListState = at("");

describe("the list's URL", () => {
  it("reads every param, and writes the defaults out", () => {
    const url = `/requests/?list=involved&q=safety&needs_you=1&waiting=${DEPT}&by=${PERSON}&sort=risk`;
    const s = listStateFrom(new URL(url, "http://x").searchParams);
    expect(s).toEqual({
      list: "involved",
      q: "safety",
      needsYou: true,
      waiting: DEPT,
      by: PERSON,
      sort: "risk",
    });
    expect(listHref(s)).toBe(url);
    expect(listHref(BASE)).toBe("/requests/");
  });

  it("reads an unknown value as the default", () => {
    expect(at("list=everything&sort=alpha&waiting=you&by=sofia&needs_you=yes")).toEqual(BASE);
    expect(at(`list=completed&needs_you=1&waiting=${DEPT}`)).toMatchObject({
      needsYou: false,
      waiting: null,
    });
    expect(at(`by=${PERSON}`).by).toBeNull(); // never on My requests: it's always you
    expect(at(`q=${"x".repeat(250)}`).q).toHaveLength(200);
    expect(at("q=safe%00ty").q).toBe("safety");
  });

  it("carries the search and sort to another tab, and clears the toggle and filters", () => {
    const s = at(`q=safety&needs_you=1&waiting=agent&sort=created`);
    expect(listHref({ ...s, ...onTab("completed") })).toBe(
      "/requests/?list=completed&q=safety&sort=created",
    );
  });

  it("asks the API for the state, trimmed", () => {
    expect(listQuery(at(`q=%20safety%20&needs_you=1&waiting=agent`))).toEqual({
      scope: "mine",
      sort: "updated",
      q: "safety",
      needs_you: "true",
      waiting: "agent",
    });
    expect(listQuery({ ...at("list=archived"), by: PERSON })).toMatchObject({ raised_by: PERSON });
  });
});

const NAMES = { waiting: "finance", by: "Sofia Lindqvist" };

describe("the status line", () => {
  it("counts the list, then says what's hidden and offers the right Clear", () => {
    const words = (s: ListState, total: number, all: number | null) =>
      statusOf(s, { total, all, names: NAMES })
        .map((p) => (typeof p === "string" ? p : p.strong))
        .join("");
    expect(words(BASE, 18, 18)).toBe("18 requests");
    expect(words(BASE, 1, 1)).toBe("1 request");
    expect(words({ ...BASE, needsYou: true }, 9, 18)).toBe("9 of 18 need you");
    expect(words({ ...BASE, q: "safety", needsYou: true }, 2, 18)).toBe(
      "2 of 18 match “safety” and need you",
    );
    expect(words({ ...BASE, waiting: DEPT }, 6, 18)).toBe("6 of 18 waiting on finance");
    expect(words({ ...BASE, waiting: "agent" }, 1, 18)).toBe("1 of 18 waiting on an agent");
    expect(words({ ...BASE, q: "safety" }, 4, null)).toBe("4 match “safety”");
    expect(clearLabel(BASE)).toBeNull();
    expect(clearLabel({ ...BASE, q: "safety" })).toBe("Clear search");
    expect(clearLabel({ ...BASE, needsYou: true })).toBe("Clear filters");
    expect(clearLabel({ ...BASE, q: "safety", waiting: DEPT })).toBe("Clear all");
  });
});

describe("why a list is empty", () => {
  const counts = { mine: 0, involved: 0, completed: 1, archived: 2 };
  const empty = (s: ListState, c = counts) =>
    emptyOf(s, { counts: c, needsYou: 9, names: NAMES, project: "Anaplan Test" });

  it("keeps each tab's own words with no search or filter", () => {
    expect(empty(BASE)).toMatchObject({
      title: "No open requests of yours",
      actions: [{ kind: "home" }],
    });
    expect(empty(at("list=involved")).title).toBe("Nothing involves you yet");
  });

  it("points to the tabs that match, keeping the search", () => {
    expect(empty({ ...BASE, q: "1048" })).toEqual({
      title: "No matches in My requests",
      body: "“1048” matches 1 in Completed and 2 in Archived.",
      actions: [
        { kind: "tab", list: "completed", label: "Show it in Completed" },
        { kind: "tab", list: "archived", label: "Show them in Archived" },
      ],
    });
  });

  it("says what search covers when nothing matches anywhere", () => {
    const none = { mine: 0, involved: 0, completed: 0, archived: 0 };
    expect(empty({ ...BASE, q: "payroll tax" }, none)).toMatchObject({
      title: "Nothing matches “payroll tax”",
      actions: [{ kind: "clear_q" }],
    });
    expect(empty({ ...BASE, q: "payroll tax" }, none).body).toContain(
      "all four lists of Anaplan Test",
    );
  });

  it("says where the rest are when the toggle hides them all, and names a hiding filter", () => {
    const mine = { ...counts, mine: 18 };
    expect(empty({ ...BASE, needsYou: true }, mine)).toEqual({
      title: "Nothing needs you",
      body: "Your next steps show here. 18 requests are with someone else or an agent.",
      actions: [{ kind: "needs_off" }],
    });
    expect(empty({ ...BASE, waiting: DEPT }, mine)).toEqual({
      title: "None waiting on finance",
      body: "18 requests match without the Waiting on filter.",
      actions: [{ kind: "remove", filter: "waiting" }],
    });
    // With Needs you on, the ones the filter hides are among the 9 that need you.
    expect(empty({ ...BASE, needsYou: true, waiting: DEPT }, mine).body).toBe(
      "9 requests match without the Waiting on filter.",
    );
  });
});

describe("the filter options", () => {
  const first = {
    rows: [],
    total: 3,
    counts: { mine: 3, involved: 0, completed: 0, archived: 0 },
    needs_you: 1,
    facets: {
      waiting: [{ id: DEPT, label: "finance", count: 2 }],
      raised_by: [{ id: PERSON, name: "Sofia Lindqvist", count: 3 }],
    },
  };

  it("lists Waiting on's agent and departments, a zero disabled, and a lost choice by its last name", () => {
    const options = waitingOptions(BASE, first, {});
    expect(options.map((o) => [o.label, o.count, o.disabled, o.group])).toEqual([
      ["Anyone", undefined, undefined, undefined],
      ["An agent working", "0", true, undefined],
      ["finance", "2", false, "Departments"],
    ]);
    const lost = "department:11111111-2222-4333-8444-555555555555";
    const kept = waitingOptions({ ...BASE, waiting: lost }, first, { [lost]: "HR" });
    expect(kept.at(-1)).toMatchObject({ id: lost, label: "HR", count: "0", disabled: false });
    expect(namesOf({ ...BASE, waiting: lost }, { [lost]: "HR" })).toEqual({
      waiting: "HR",
      by: null,
    });
  });

  it("shows Raised by off My requests, with two or more requesters or one chosen", () => {
    const involved = at("list=involved");
    expect(showsRaisedBy(involved, first)).toBe(false);
    expect(showsRaisedBy({ ...involved, by: PERSON }, first)).toBe(true);
    const two = {
      ...first,
      facets: {
        ...first.facets,
        raised_by: [...first.facets.raised_by, { id: "p2", name: "Ana", count: 1 }],
      },
    };
    expect(showsRaisedBy(involved, two)).toBe(true);
    expect(showsRaisedBy(BASE, two)).toBe(false);
    expect(raisedByOptions(involved, two, {}).map((o) => o.label)).toEqual([
      "Anyone",
      "Sofia Lindqvist",
      "Ana",
    ]);
  });
});
