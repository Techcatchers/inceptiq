// Finding a request: the URL round trip, the search
// after its pause (/ and Esc), the Needs you toggle and its count, Waiting on's chip and remove, the
// status words and their Clear, Searching over the old rows, the empty states with their way out,
// marks and the snippet, Show more's focus and count, and the loading and error states.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { crList, summary } from "@/test/cr-list";
import type { S } from "@/test/fixtures";
import { serveCr, server } from "@/test/msw";
import { at, follow, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { act, stageAt } from "@/test/stage";
import { RequestsIndex } from "./RequestsIndex";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const FINANCE = "department:7d1e5f3a-2b4c-4d6e-8f90-a1b2c3d4e5f6";

beforeEach(() => {
  follow();
});
afterEach(() => {
  nav.push.mockReset();
  nav.replace.mockReset();
});

const row = (n: number, over: Partial<S["CrSummary"]> = {}) =>
  summary({
    id: `CR-${String(1000 + n)}`,
    title: `Request ${String(n)}`,
    stage: stageAt({
      step: "understand",
      state: "waiting",
      label: "Waiting on answers from finance",
    }),
    ...over,
  });
const YOURS = row(70, {
  title: "Formula for safety stock unit",
  stage: stageAt({
    step: "approve",
    state: "action",
    label: "Ready",
    action: act("Approve the behaviour", { primary: true }),
  }),
});

type Reply = (params: URLSearchParams) => S["CrList"] | null | Promise<S["CrList"] | null>;

/** list_crs as `reply` says; null is a 503. Records each query. */
function serveList(reply: Reply) {
  serveCr({});
  const asked: URLSearchParams[] = [];
  server.use(
    http.get("/api/projects/:pid/crs", async ({ request }) => {
      const params = new URL(request.url).searchParams;
      asked.push(params);
      const body = await reply(params);
      return body
        ? HttpResponse.json(body)
        : HttpResponse.json({ detail: "INCEPTIQ didn't respond." }, { status: 503 });
    }),
  );
  return asked;
}

const COUNTS = { mine: 18, involved: 0, completed: 5, archived: 0 };
const flat = (rows: S["CrSummary"][], over: Partial<S["CrList"]> = {}) =>
  crList(rows, { counts: COUNTS, total: 18, needs_you: 9, ...over });

describe("the URL", () => {
  it("loads its state, sends all of it, and a typed search replaces the URL after a pause", async () => {
    const asked = serveList(() => flat([YOURS]));
    at("/requests/?q=safety&needs_you=1&sort=risk");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: /safety stock/ });
    const list = asked.find((p) => p.get("limit") === "25");
    expect(list?.get("q")).toBe("safety");
    expect(list?.get("needs_you")).toBe("true");
    expect(list?.get("sort")).toBe("risk");
    // The tab counts before the search, for "1 of 18 match": one small read.
    expect(asked.find((p) => p.get("limit") === "1")?.has("q")).toBe(false);
    expect(screen.getByRole("searchbox", { name: "Search requests" })).toHaveValue("safety");
    expect(screen.getByRole("checkbox", { name: "Needs you" })).toBeChecked();
    expect(screen.getByRole("button", { name: /Sort: Highest risk/ })).toBeVisible();
    await user.type(screen.getByRole("searchbox"), " stock");
    await waitFor(() => {
      expect(nav.replace).toHaveBeenLastCalledWith(
        "/requests/?q=safety+stock&needs_you=1&sort=risk",
        { scroll: false },
      );
    });
    // A tab change is a push: the search and sort carry, the toggle clears.
    await user.click(screen.getByRole("tab", { name: /Completed/ }));
    expect(nav.push).toHaveBeenCalledWith("/requests/?list=completed&q=safety+stock&sort=risk");
  });

  it("focuses the search on /, and Esc clears it at once", async () => {
    serveList(() => flat([YOURS]));
    at("/requests/?q=safety");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: /safety stock/ });
    await user.click(document.body);
    await user.keyboard("/");
    const field = screen.getByRole("searchbox", { name: "Search requests" });
    expect(field).toHaveFocus();
    expect(field).toHaveAttribute("aria-keyshortcuts", "/");
    await user.keyboard("{Escape}");
    expect(field).toHaveValue("");
    expect(nav.replace).toHaveBeenCalledWith("/requests/", { scroll: false });
  });
});

describe("Needs you and Waiting on", () => {
  it("counts the tab's requests that need you, and the toggle keeps only those", async () => {
    const asked = serveList((p) =>
      p.get("needs_you") ? flat([YOURS], { total: 1 }) : flat([YOURS, row(2)]),
    );
    at("/requests/");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: /safety stock/ });
    const toggle = screen.getByRole("checkbox", { name: "Needs you" });
    expect(toggle).toHaveAccessibleDescription("9");
    await user.click(toggle);
    expect(nav.replace).toHaveBeenCalledWith("/requests/?needs_you=1", { scroll: false });
    const status = await screen.findByText(/of 18/);
    expect(status.closest("[role=status]")).toHaveTextContent(/^1 of 18 need you$/);
    expect(asked.at(-1)?.get("needs_you")).toBe("true");
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(nav.replace).toHaveBeenLastCalledWith("/requests/", { scroll: false });
  });

  it("becomes the chip when Waiting on is chosen, and its remove puts focus back on it", async () => {
    const facets = { waiting: [{ id: FINANCE, label: "finance", count: 6 }], raised_by: [] };
    serveList((p) => flat([YOURS], { facets, total: p.get("waiting") ? 6 : 18 }));
    at("/requests/");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: /safety stock/ });
    await user.click(screen.getByRole("button", { name: "Waiting on: Anyone" }));
    const list = await screen.findByRole("listbox", { name: "Waiting on" });
    expect(within(list).getByRole("option", { name: /An agent working/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(within(list).getByRole("group", { name: "Departments" })).toBeVisible();
    await user.click(within(list).getByRole("option", { name: /finance/ }));
    expect(nav.replace).toHaveBeenCalledWith(`/requests/?waiting=${FINANCE}`, { scroll: false });
    expect(await screen.findByRole("button", { name: "Waiting on: finance" })).toBeVisible();
    expect(await screen.findByText(/6 of 18/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Remove the Waiting on filter" }));
    expect(nav.replace).toHaveBeenLastCalledWith("/requests/", { scroll: false });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Waiting on: Anyone" })).toHaveFocus();
    });
    expect(screen.queryByRole("button", { name: /Remove the/ })).not.toBeInTheDocument();
  });
});

describe("the states", () => {
  it("keeps the old rows while a new search loads, and says Searching", async () => {
    serveList(async (p) => {
      if (p.get("q")) await delay("infinite");
      return flat([YOURS]);
    });
    at("/requests/");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: /safety stock/ });
    await user.type(screen.getByRole("searchbox"), "quota");
    expect(await screen.findByText("Searching")).toBeVisible();
    expect(screen.getByRole("link", { name: /safety stock/ })).toBeVisible();
  });

  it("marks a hit, and a hit only in the request's words shows its snippet", async () => {
    const hit = row(59, {
      title: "Quarterly attainment in Rep Commission Summary",
      match: {
        field: "text",
        snippet: "…compares Monthly Bookings against Quarterly Quota for each rep.",
      },
    });
    serveList(() => flat([hit], { total: 1 }));
    at("/requests/?q=quota");
    renderApp(<RequestsIndex />);
    const link = await screen.findByRole("link", { name: /Quarterly attainment/ });
    const item = link.closest("li") as HTMLElement;
    expect(item).toHaveTextContent(
      "In the request: “…compares Monthly Bookings against Quarterly Quota for each rep.”",
    );
    expect(within(item).getByText("Quota", { selector: "mark" })).toBeVisible();
  });

  it("points to another tab that matches, keeping the search", async () => {
    serveList(() => crList([], { counts: { ...COUNTS, mine: 0, completed: 1 }, total: 0 }));
    at("/requests/?q=1048");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    expect(await screen.findByRole("heading", { name: "No matches in My requests" })).toBeVisible();
    expect(screen.getByText("“1048” matches 1 in Completed.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Show it in Completed" }));
    expect(nav.push).toHaveBeenCalledWith("/requests/?list=completed&q=1048");
  });

  it("says nothing matches anywhere, with Clear search", async () => {
    const none = { mine: 0, involved: 0, completed: 0, archived: 0 };
    serveList(() => crList([], { counts: none, total: 0 }));
    at("/requests/?q=payroll+tax");
    renderApp(<RequestsIndex />);
    expect(
      await screen.findByRole("heading", { name: "Nothing matches “payroll tax”" }),
    ).toBeVisible();
    expect(screen.getAllByRole("button", { name: "Clear search" }).length).toBeGreaterThan(0);
  });

  it("says nothing needs you, and Show every request turns the toggle off", async () => {
    serveList(() => crList([], { counts: COUNTS, total: 0, needs_you: 0 }));
    at("/requests/?needs_you=1");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    expect(await screen.findByRole("heading", { name: "Nothing needs you" })).toBeVisible();
    expect(screen.getByText(/18 requests are with someone else or an agent/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Show every request" }));
    expect(nav.replace).toHaveBeenCalledWith("/requests/", { scroll: false });
  });

  it("names a filter that hides everything, by the name it last had", async () => {
    const facets = { waiting: [{ id: FINANCE, label: "finance", count: 6 }], raised_by: [] };
    serveList((p) =>
      p.get("waiting") ? crList([], { counts: COUNTS, total: 0 }) : flat([YOURS], { facets }),
    );
    at("/requests/");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: /safety stock/ });
    await user.click(screen.getByRole("button", { name: "Waiting on: Anyone" }));
    await user.click(await screen.findByRole("option", { name: /finance/ }));
    expect(await screen.findByRole("heading", { name: "None waiting on finance" })).toBeVisible();
    expect(screen.getByText("18 requests match without the Waiting on filter.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Remove the filter" }));
    expect(nav.replace).toHaveBeenLastCalledWith("/requests/", { scroll: false });
  });

  it("draws the toolbar and skeleton rows while it loads, then the error with Try again", async () => {
    let fail = true;
    serveList(async () => {
      await delay(50);
      return fail ? null : flat([YOURS]);
    });
    at("/requests/");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    expect(screen.getByRole("searchbox", { name: "Search requests" })).toBeVisible();
    expect(screen.getByText("Loading requests")).toBeVisible();
    expect(await screen.findByText("Requests didn't load")).toBeVisible();
    expect(screen.getByRole("searchbox", { name: "Search requests" })).toBeVisible();
    fail = false;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: /safety stock/ })).toBeVisible();
  });
});

describe("Show more", () => {
  const MANY = Array.from({ length: 30 }, (_, i) => row(i + 1));

  it("adds the next 25, moves focus to the first new row and says how many show", async () => {
    const asked = serveList((p) => {
      const offset = Number(p.get("offset"));
      return flat(MANY.slice(offset, offset + 25), { total: 30 });
    });
    at("/requests/");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: "Request 1" });
    expect(screen.getAllByRole("listitem")).toHaveLength(25);
    expect(screen.getByText("Showing 25 of 30")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Show more" }));
    await waitFor(() => {
      expect(screen.getByRole("link", { name: "Request 26" })).toHaveFocus();
    });
    expect(asked.at(-1)?.get("offset")).toBe("25");
    expect(screen.getAllByRole("listitem")).toHaveLength(30);
    expect(screen.getByText("Showing 30 of 30")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
  });

  it("keeps the rows when the next page fails, with its error under them", async () => {
    serveList((p) => (p.get("offset") === "0" ? flat(MANY.slice(0, 25), { total: 30 }) : null));
    at("/requests/");
    const user = userEvent.setup();
    renderApp(<RequestsIndex />);
    await screen.findByRole("link", { name: "Request 1" });
    await user.click(screen.getByRole("button", { name: "Show more" }));
    expect(await screen.findByText("The next requests didn't load")).toBeVisible();
    expect(screen.getAllByRole("listitem")).toHaveLength(25);
  });
});
