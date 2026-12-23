// Requests' tabs, rows and polling: one flat list a tab, each tab
// with its count, the Needs you tag on a row that needs you (its words stay ink-muted), the row's
// time its last update, who raised it on Involved and Archived, each tab's empty state, and the 15 s
// read again while a row runs.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { crList, summary } from "@/test/cr-list";
import type { S } from "@/test/fixtures";
import { serve, serveCr, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { act, stageAt } from "@/test/stage";
import { RequestsIndex } from "./RequestsIndex";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.push.mockClear();
  nav.replace.mockClear();
});

const ROW = summary({
  id: "CR-1042",
  title: "Pay 8% commission on closed deals",
  status: "awaiting_answers",
  status_at: "2026-11-13T10:00:00Z",
  stage: stageAt({
    step: "understand",
    state: "waiting",
    label: "Waiting on answers from Finance",
  }),
});
const THEIRS = summary({
  ...ROW,
  id: "CR-1051",
  title: "ERPNext sales invoice grand total",
  raised_by: { id: "p-1", display_name: "Sofia Lindqvist" },
  departments: [
    { id: "d-1", name: "Finance" },
    { id: "d-2", name: "Software" },
  ],
});
const APPROVE = summary({
  id: "CR-1043",
  title: "Pay the accelerator above 120%",
  stage: stageAt({
    step: "approve",
    state: "action",
    label: "PROTOLAB's results are ready for you to approve",
    agent: "PROTOLAB",
    action: act("Approve the behaviour", { tab: "simulate", at: "approve", primary: true }),
  }),
});
const SIMULATING = summary({
  id: "CR-1044",
  title: "Split commission 60/40",
  stage: stageAt({
    step: "simulate",
    state: "running",
    label: "PROTOLAB is simulating",
    agent: "PROTOLAB",
  }),
});

type Lists = Partial<Record<"mine" | "involved" | "completed" | "archived", S["CrSummary"][]>>;

/** Each tab's rows (Mine has ROW by default), counted on every tab. Records each query asked. */
function serveLists(lists: Lists = {}) {
  serveCr({});
  const all = { mine: [ROW], involved: [], completed: [], archived: [], ...lists };
  const counts = {
    mine: all.mine.length,
    involved: all.involved.length,
    completed: all.completed.length,
    archived: all.archived.length,
  };
  const asked: URLSearchParams[] = [];
  server.use(
    http.get("/api/projects/:pid/crs", ({ request }) => {
      const params = new URL(request.url).searchParams;
      asked.push(params);
      const scope = (params.get("scope") ?? "mine") as keyof typeof all;
      return HttpResponse.json(crList(all[scope], { counts }));
    }),
  );
  return asked;
}

const scopes = (asked: URLSearchParams[]) => asked.map((p) => p.get("scope"));

describe("Requests", () => {
  it("opens on My requests, each tab named with its count, and a tab is in the URL", async () => {
    const asked = serveLists({ completed: [THEIRS] });
    at("/requests/");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    expect(await screen.findByRole("link", { name: /Pay 8% commission/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "My requests, 1", selected: true })).toBeVisible();
    expect(screen.getByRole("tab", { name: "Completed, 1" })).toBeVisible();
    expect(screen.getByRole("tab", { name: "Archived, 0" })).toBeVisible();
    expect(scopes(asked)).toEqual(["mine"]);
    expect(Object.fromEntries(asked[0] ?? [])).toEqual({
      scope: "mine",
      sort: "updated",
      limit: "25",
      offset: "0",
    });
    await user.click(screen.getByRole("tab", { name: /Involved/ }));
    expect(nav.push).toHaveBeenCalledWith("/requests/?list=involved");
  });

  it("is one flat list on every tab: no Needs you or In progress groups", async () => {
    serveLists({ mine: [APPROVE, ROW] });
    at("/requests/");
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: /accelerator/ });
    expect(screen.queryByRole("group")).not.toBeInTheDocument();
    // The list's name is a visually hidden h2; the tab already shows it.
    expect(screen.getByRole("heading", { name: "My requests", level: 2 })).toHaveClass("sr-only");
    expect(screen.getAllByRole("status")[0]).toHaveTextContent("2 requests");
  });

  it("tags a row that needs you, its words ink-muted, and keeps the row one link to For you", async () => {
    serveLists({ mine: [APPROVE, ROW] });
    at("/requests/");
    renderApp(<RequestsIndex />);
    const row = (await screen.findByRole("link", { name: /accelerator/ })).closest("li");
    expect(row).toHaveTextContent("Needs youStep 3 of 4, Approve: Approve the behaviour");
    expect(within(row as HTMLElement).getByText("Needs you").parentElement).not.toHaveClass(
      "font-medium",
    );
    expect(within(row as HTMLElement).queryByRole("button")).toBeNull();
    expect(screen.getByRole("link", { name: /accelerator/ })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1043&tab=foryou",
    );
    const waiting = screen.getByRole("link", { name: /Pay 8%/ }).closest("li");
    expect(waiting).not.toHaveTextContent("Needs you");
  });

  it("dates a row by its last update, the API's, and says so on hover", async () => {
    const updated = "2026-11-23T05:50:00Z";
    serveLists({ mine: [{ ...SIMULATING, updated_at: updated }] });
    at("/requests/");
    renderApp(<RequestsIndex />);
    const row = (await screen.findByRole("link", { name: /Split commission/ })).closest("li");
    const time = row?.querySelector("time");
    expect(time).toHaveAttribute("datetime", updated);
    expect(time?.getAttribute("title")).toMatch(/^Updated 23 Nov 2026/);
  });

  it("shows when a row was raised under Newest, and labels the column Raised", async () => {
    serveLists({ mine: [{ ...ROW, created_at: "2026-11-01T09:00:00Z" }] });
    at("/requests/?sort=created");
    renderApp(<RequestsIndex />);
    const row = (await screen.findByRole("link", { name: /Pay 8%/ })).closest("li");
    expect(row?.querySelector("time")).toHaveAttribute("datetime", "2026-11-01T09:00:00Z");
    // The column label strip (hidden from screen readers) names the time it shows.
    expect(document.querySelector(":has(> [role=status]) + [aria-hidden]")).toHaveTextContent(
      "IDRaisedRisk",
    );
    expect(screen.getByRole("button", { name: /Sort: Newest/ })).toBeVisible();
  });

  it("puts a Jira key under the ID", async () => {
    const jira = {
      system: "jira",
      key: "REQ-1",
      url: "https://example.atlassian.net/browse/REQ-1",
    };
    serveLists({ mine: [{ ...ROW, external: jira }] });
    at("/requests/");
    renderApp(<RequestsIndex />);
    const row = (await screen.findByRole("link", { name: /Pay 8%/ })).closest("li");
    expect(row?.querySelector("[data-col=id]")).toHaveTextContent("CR-1042REQ-1");
  });

  it("lists completed requests flat, with no Raised by line", async () => {
    const asked = serveLists({
      completed: [{ ...ROW, id: "CR-1040", title: "Quarterly SPIFF" }, THEIRS],
    });
    at("/requests/?list=completed");
    renderApp(<RequestsIndex />);
    expect(await screen.findByRole("link", { name: /Quarterly SPIFF/ })).toBeInTheDocument();
    const theirs = screen.getByRole("link", { name: /ERPNext sales invoice/ }).closest("li");
    expect(theirs).not.toHaveTextContent("Raised by");
    expect(screen.getByRole("tab", { name: "Completed, 2", selected: true })).toBeVisible();
    expect(scopes(asked)).toEqual(["completed"]);
  });

  it("says who raised an involved request and the departments it involves", async () => {
    serveLists({ involved: [THEIRS] });
    at("/requests/?list=involved");
    renderApp(<RequestsIndex />);
    const row = (await screen.findByRole("link", { name: /ERPNext sales invoice/ })).closest("li");
    expect(row).toHaveTextContent("Raised by Sofia Lindqvist · Involves Finance and Software");
  });

  it("has an Archived tab, after Completed, whose rows say where they were", async () => {
    const archived = {
      ...ROW,
      stage: stageAt({ step: "approve", state: "stopped", label: "Archived by you" }),
    };
    serveLists({ archived: [archived] });
    at("/requests/?list=archived");
    renderApp(<RequestsIndex />);
    const row = (await screen.findByRole("link", { name: /Pay 8%/ })).closest("li");
    expect(row).toHaveTextContent("Archived by you · at Approve");
    const tabs = screen.getAllByRole("tab").map((t) => t.firstChild?.textContent);
    expect(tabs).toEqual(["My requests", "Involved", "Completed", "Archived"]);
  });

  it.each([
    ["/requests/", "No open requests of yours", "Describe a change on Home"],
    ["/requests/?list=involved", "Nothing involves you yet", null],
    ["/requests/?list=completed", "Nothing completed yet", null],
    ["/requests/?list=archived", "Nothing archived", null],
  ])("says why %s is empty, the toolbar still there", async (url, title, action) => {
    serveLists({ mine: [] });
    at(url);
    renderApp(<RequestsIndex />);
    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
    expect(screen.getByRole("searchbox", { name: "Search requests" })).toBeVisible();
    if (action) expect(screen.getByRole("link", { name: action })).toHaveAttribute("href", "/");
  });

  it("names its project, with Change on Home", async () => {
    serveLists();
    at("/requests/");
    renderApp(<RequestsIndex />);
    const change = await screen.findByRole("link", { name: "Change on Home" });
    expect(change).toHaveAttribute("href", "/?choose=project");
    expect(change.closest("p")).toHaveTextContent("Commission FY27·Change on Home");
  });

  it("asks for a project on Home first when none is chosen and there are several", async () => {
    serve({
      projects: [
        { id: "prj_comp", slug: "comp-fy27", name: "Commission FY27" },
        { id: "prj_snop", slug: "snop-2027", name: "S&OP 2027" },
      ],
    });
    at("/requests/");
    renderApp(<RequestsIndex />);
    expect(await screen.findByText("Choose a project first")).toBeInTheDocument();
    expect(screen.queryByRole("tab")).not.toBeInTheDocument();
  });
});

describe("Requests' polling", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("reads the list again every 15 s while a row is running", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const asked = serveLists({ mine: [SIMULATING] });
    at("/requests/");
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: /Split commission/ });
    expect(asked).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(15_000);
    await vi.waitFor(() => {
      expect(asked).toHaveLength(2);
    });
  });

  it("doesn't read a list again with no running row", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const asked = serveLists({ mine: [APPROVE] });
    at("/requests/");
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: /accelerator/ });
    await vi.advanceTimersByTimeAsync(45_000);
    expect(asked).toHaveLength(1);
  });
});
