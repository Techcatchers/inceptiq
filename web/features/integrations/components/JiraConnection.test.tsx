// A Jira connection's page (ADR 0011 §6): projects with counts and
// what changed but wasn't re-read, "Make CRs from" read and edited in place, and "Waiting for an
// owner" with the "This is…" picker through releasing to released. Non-admins see it all read-only.
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  AS_EDITOR,
  HELD,
  INTEGRATIONS,
  JIRA,
  JIRA_INTEGRATION,
  PEOPLE,
  REQ,
} from "@/test/fixtures";
import { serve, server } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { IntegrationsPage } from "./IntegrationsPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  vi.useRealTimers();
});

const PAGE = "/integrations/?connection=con_jira";
const VIEWER = { role: "viewer", user: "ola.nwosu" } as const;
const integrations = [...INTEGRATIONS, JIRA_INTEGRATION];
const NO_FILTER = { ...JIRA, scope: { ...JIRA.scope, intake: null } };
const STORED = {
  ...JIRA,
  sync: {
    resources: {
      ...(JIRA.sync.resources as object),
      [REQ]: {
        status: "ok",
        finished_at: "2026-11-15T11:02:10Z",
        issues: 142,
        components: 3,
        stored: [{ key: "REQ-7", cr_id: "CR-1042", at: "2026-11-15T10:58:00Z" }],
      },
    },
  },
};

function puts() {
  const sent: { scope: { intake: unknown } }[] = [];
  server.use(
    http.put("/api/projects/:pid/connections/:id", async ({ request }) => {
      const body = (await request.json()) as { scope: { intake: { filter: string } | null } };
      sent.push(body);
      if (body.scope.intake?.filter.includes("statuss")) {
        return HttpResponse.json(
          { type: "filter_refused", detail: "Field 'statuss' does not exist." },
          { status: 422 },
        );
      }
      const intake = body.scope.intake && { ...body.scope.intake, since: JIRA.created_at };
      return HttpResponse.json({ ...JIRA, scope: { ...body.scope, intake } });
    }),
  );
  return sent;
}

describe("A Jira connection", () => {
  it("lists its projects with counts, and the saved filter with who saved it", async () => {
    serve({ connections: [JIRA], integrations });
    at(PAGE);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("heading", { name: "Jira Healthy", level: 1 })).toBeVisible();
    expect(screen.getByText("checks every 30 s")).toBeVisible();
    const projects = screen.getByRole("list", { name: "projects Commission FY27 uses" });
    expect(within(projects).getByText(/kestrel\.atlassian\.net · 142\sissues/)).toBeVisible();
    expect(within(projects).getByText("DISP")).toHaveAttribute("translate", "no");
    expect(screen.getByText("labels = inceptiq AND statusCategory != Done")).toBeVisible();
    expect(
      await screen.findByText(
        /^Inside REQ and DISP\. Saved by Sofia Lindqvist on 15 Nov at \d\d:41:/,
      ),
    ).toHaveTextContent(/never the backlog\. 12 matched when it was saved\.$/);
    expect(screen.getByRole("button", { name: "Edit filter" })).toBeVisible();
    // Nothing is waiting: no card for it.
    expect(screen.queryByText("Waiting for an owner")).not.toBeInTheDocument();
  });

  it("says when there's no filter, and admins add one", async () => {
    serve({ connections: [NO_FILTER], integrations });
    const sent = puts();
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByText(
        "No filter. REQ and DISP are read for context only, and no requests are made from Jira.",
      ),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Add a filter" }));
    const field = screen.getByRole("textbox", { name: "Filter (JQL)" });
    await waitFor(() => {
      expect(field).toHaveFocus();
    });
    await user.type(field, "labels = inceptiq");
    await user.click(screen.getByRole("button", { name: "Save filter" }));
    expect(
      await screen.findByText("Filter saved. Issues updated from now on become requests."),
    ).toBeInTheDocument();
    expect(sent[0]?.scope.intake).toEqual({ filter: "labels = inceptiq" });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Edit filter" })).toHaveFocus();
    });
  });

  it("edits the filter in place: a refusal keeps it open, an empty save removes it", async () => {
    serve({ connections: [JIRA], integrations });
    const sent = puts();
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Edit filter" }));
    const field = screen.getByRole("textbox", { name: "Filter (JQL)" });
    expect(field).toHaveValue("labels = inceptiq AND statusCategory != Done");
    expect(screen.getByText(/Saving starts the clock again/)).toBeVisible();
    await user.clear(field);
    await user.type(field, "statuss = Done");
    await user.click(screen.getByRole("button", { name: "Save filter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Jira says: Field 'statuss' does not exist. Nothing was saved.",
    );
    expect(field).toHaveFocus();
    expect(field).toHaveAttribute("aria-invalid", "true");
    await user.clear(field);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save filter" }));
    expect(
      await screen.findByText("Filter removed. No requests are made from Jira."),
    ).toBeInTheDocument();
    expect(sent.at(-1)?.scope.intake).toBeNull();
    expect(screen.getByText(/^No filter\./)).toBeVisible();
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Make CRs from" })).toHaveFocus();
    });
  });

  it("cancels an edit and puts focus back on Edit filter", async () => {
    serve({ connections: [JIRA], integrations });
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Edit filter" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("textbox", { name: "Filter (JQL)" })).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Edit filter" })).toHaveFocus();
    });
  });

  it("lists an edit stored on a CR but not re-read, under its project", async () => {
    serve({ connections: [STORED], integrations });
    at(PAGE);
    renderApp(<IntegrationsPage />);
    const stored = await screen.findByRole("region", { name: "Changed in Jira, not re-read" });
    expect(stored).toHaveTextContent(
      /REQ-7 changed at \d\d:58\. Stored on CR-1042, not re-read: LOGIQ re-reads only while questions are open\./,
    );
    expect(within(stored).getByRole("link", { name: "REQ-7 (opens in Jira)" })).toHaveAttribute(
      "href",
      "https://kestrel.atlassian.net/browse/REQ-7",
    );
    expect(within(stored).getByRole("link", { name: "CR-1042" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1042&tab=conversation",
    );
    expect(within(stored).getByText("Not re-read")).toBeVisible();
  });
});

describe("Waiting for an owner", () => {
  it("lists the held issues, linked out to Jira, with who reported them", async () => {
    serve({ connections: [JIRA], integrations, held: HELD });
    at(PAGE);
    renderApp(<IntegrationsPage />);
    const list = await screen.findByRole("list", { name: "Issues waiting for an owner" });
    expect(screen.getByText("2 issues")).toBeVisible();
    expect(within(list).getByRole("link", { name: "REQ-9 (opens in Jira)" })).toHaveAttribute(
      "href",
      "https://kestrel.atlassian.net/browse/REQ-9",
    );
    expect(within(list).getAllByRole("listitem")[0]).toHaveTextContent(
      /Reported by Lena B\. in Jira · held since \d\d:48/,
    );
    expect(
      within(list).getByRole("button", { name: "This is Who is Lena B. in Commission FY27?" }),
    ).toBeVisible();
    expect(screen.getByText(/Say who each reporter is/)).toBeVisible();
  });

  it("opens the anchored picker: confirm waits for a choice; Cancel and Esc give focus back", async () => {
    serve({ connections: [JIRA], integrations, held: HELD });
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    const open = await screen.findByRole("button", { name: /Who is Lena B\./ });
    await user.click(open);
    const dialog = await screen.findByRole("dialog", { name: "Lena B. in Jira is" });
    const filter = within(dialog).getByRole("searchbox", { name: "Filter people" });
    await waitFor(() => {
      expect(filter).toHaveFocus();
    });
    expect(within(dialog).getByRole("option", { name: /Lena Brandt/ })).toHaveTextContent(
      "lena.brandt",
    );
    expect(within(dialog).getByRole("button", { name: "This is" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Who is Lena B\./ })).toHaveFocus();
    });
    await user.click(screen.getByRole("button", { name: /Who is Lena B\./ }));
    await screen.findByRole("dialog");
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Who is Lena B\./ })).toHaveFocus();
    });
  });

  it("saves the reporter's account, then releases the issue at the next check", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let held = HELD;
    let connection = JIRA;
    const patched: unknown[] = [];
    serve({ connections: [JIRA], integrations, held: HELD });
    server.use(
      http.get("/api/projects/:pid/connections/:id/held", () => HttpResponse.json(held)),
      http.get("/api/projects/:pid/connections", () => HttpResponse.json([connection])),
      http.patch("/api/people/:id", async ({ params, request }) => {
        patched.push({ id: params.id, ...((await request.json()) as object) });
        return HttpResponse.json(PEOPLE.find((p) => p.id === params.id));
      }),
    );
    at(PAGE);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: /Who is Lena B\./ }));
    await user.click(await screen.findByRole("option", { name: /Lena Brandt/ }));
    await user.click(screen.getByRole("button", { name: "This is Lena" }));
    expect(await screen.findByText("Releasing at the next check")).toBeVisible();
    const row = screen.getByRole("list", { name: "Issues waiting for an owner" }).firstElementChild;
    expect(row).toHaveTextContent(
      /Saved: Lena B\. in Jira is Lena Brandt · \d\d:\d\d\. It becomes their request within 30 s\./,
    );
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Jira Healthy", level: 1 })).toHaveFocus();
    });
    expect(
      screen.getByText("Saved. REQ-9 is released at the next check, within 30 s."),
    ).toBeInTheDocument();
    expect(patched).toEqual([{ id: "per_lena.brandt", identities: { jira: "5f1a-lena" } }]);

    // The check that takes REQ-9 off the list writes its CR on the same tick.
    held = HELD.slice(1);
    const released = [{ key: "REQ-9", cr_id: "CR-2000", at: "2026-11-15T11:02:00Z" }];
    connection = { ...JIRA, sync: { resources: { [REQ]: { status: "ok", released } } } };
    await act(() => vi.advanceTimersByTimeAsync(10_000));
    expect(await within(row as HTMLElement).findByText(/^Released/)).toBeVisible();
    expect(within(row as HTMLElement).getByRole("link", { name: "CR-2000" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-2000&tab=conversation",
    );
    expect(row).toHaveTextContent(/Lena B\. in Jira is Lena Brandt · request made at \d\d:02/);
    expect(screen.getByText("1 issue")).toBeVisible();
    expect(
      screen.getByText("REQ-9 released: it's now CR-2000, Lena Brandt's request."),
    ).toBeInTheDocument();
  });

  it("says an issue that left the list with no CR named is no longer waiting, claiming no CR", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let held = HELD;
    serve({ connections: [JIRA], integrations, held: HELD });
    server.use(http.get("/api/projects/:pid/connections/:id/held", () => HttpResponse.json(held)));
    at(PAGE);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: /Who is Lena B\./ }));
    await user.click(await screen.findByRole("option", { name: /Lena Brandt/ }));
    await user.click(screen.getByRole("button", { name: "This is Lena" }));
    await screen.findByText("Releasing at the next check");
    held = HELD.slice(1);
    await act(() => vi.advanceTimersByTimeAsync(10_000));
    expect(await screen.findByText("No longer waiting")).toBeVisible();
    expect(screen.queryByText(/^Released/)).toBeNull();
    expect(screen.getByText("REQ-9 is no longer waiting.")).toBeInTheDocument();
  });

  it("stops the releasing re-reads 60 s after the save, even when they fail", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    serve({ connections: [JIRA], integrations, held: HELD });
    at(PAGE);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: /Who is Lena B\./ }));
    await user.click(await screen.findByRole("option", { name: /Lena Brandt/ }));
    await user.click(screen.getByRole("button", { name: "This is Lena" }));
    await screen.findByText("Releasing at the next check");
    let reads = 0;
    server.use(
      http.get("/api/projects/:pid/connections/:id/held", () => {
        reads += 1;
        return HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 });
      }),
    );
    await act(() => vi.advanceTimersByTimeAsync(61_000));
    expect(await screen.findByText(/^Not released yet/)).toBeVisible();
    // The list it had stays; no "didn't load" for a re-read that failed.
    expect(screen.queryByText("The issues waiting for an owner didn't load")).toBeNull();
    const after = reads;
    await act(() => vi.advanceTimersByTimeAsync(30_000));
    expect(reads).toBe(after);
  });

  it("says when the next check didn't pick it up, and offers This is again", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    serve({ connections: [JIRA], integrations, held: HELD });
    at(PAGE);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: /Who is Lena B\./ }));
    await user.click(await screen.findByRole("option", { name: /Lena Brandt/ }));
    await user.click(screen.getByRole("button", { name: "This is Lena" }));
    expect(await screen.findByText("Releasing at the next check")).toBeVisible();
    for (let i = 0; i < 6; i++) await act(() => vi.advanceTimersByTimeAsync(10_000));
    expect(
      await screen.findByText(/^Not released yet: the next check didn't pick it up/),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: /Who is Lena B\./ })).toBeVisible();
  });

  it("reaches Business profile and the buttons by Tab from the filter", async () => {
    serve({ connections: [JIRA], integrations, held: HELD });
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: /Who is Lena B\./ }));
    const dialog = await screen.findByRole("dialog");
    await waitFor(() => {
      expect(within(dialog).getByRole("searchbox")).toHaveFocus();
    });
    await user.tab(); // the list, which scrolls
    await user.tab();
    expect(
      within(dialog).getByRole("link", { name: "Add them in Business profile" }),
    ).toHaveFocus();
    await user.tab();
    expect(within(dialog).getByRole("button", { name: "Cancel" })).toHaveFocus();
  });

  it("links a stored key out only to an https site", async () => {
    const plain = {
      ...STORED,
      resources: (STORED.resources ?? []).map((r) => ({
        ...r,
        attrs: { ...r.attrs, site_url: "http://kestrel.atlassian.net" },
      })),
    };
    serve({ connections: [plain], integrations });
    at(PAGE);
    renderApp(<IntegrationsPage />);
    const stored = await screen.findByRole("region", { name: "Changed in Jira, not re-read" });
    expect(within(stored).queryByRole("link", { name: /REQ-7/ })).toBeNull();
    expect(within(stored).getByText("REQ-7")).toBeVisible();
  });

  it("keeps a failed save's choice and says why", async () => {
    serve({ connections: [JIRA], integrations, held: HELD });
    server.use(
      http.patch("/api/people/:id", () =>
        HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 }),
      ),
    );
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: /Who is Lena B\./ }));
    await user.click(await screen.findByRole("option", { name: /Lena Brandt/ }));
    await user.click(screen.getByRole("button", { name: "This is Lena" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Couldn't save: The database is unavailable.",
    );
    expect(screen.getByRole("option", { name: /Lena Brandt/ })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("says when the list didn't load", async () => {
    serve({ connections: [JIRA], integrations });
    server.use(
      http.get("/api/projects/:pid/connections/:id/held", () =>
        HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 }),
      ),
    );
    at(PAGE);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByText("The issues waiting for an owner didn't load"),
    ).toBeInTheDocument();
  });

  it("shows viewers the same lists read-only, naming the admin", async () => {
    serve({
      connections: [AS_EDITOR(STORED)],
      integrations,
      held: HELD.map((h) => ({ ...h, reporter_account: null })),
      status: { user: VIEWER.user, role: VIEWER.role },
    });
    at(PAGE);
    renderApp(<IntegrationsPage />, VIEWER);
    expect(
      await screen.findByText(/An admin says who each reporter is: Sofia Lindqvist\./),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: /This is/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit filter" })).not.toBeInTheDocument();
    expect(screen.getByText("labels = inceptiq AND statusCategory != Done")).toBeVisible();
    expect(screen.getByRole("region", { name: "Changed in Jira, not re-read" })).toBeVisible();
    // Viewers are sent the in-scope projects' names and site: as the admin sees them, never a cloud ID.
    const projects = screen.getByRole("list", { name: "projects Commission FY27 uses" });
    expect(within(projects).queryByText(/c1d2/)).not.toBeInTheDocument();
    expect(within(projects).getByText("Change requests")).toBeVisible();
    expect(within(projects).getByText(/^kestrel\.atlassian\.net · 142/)).toBeVisible();
    expect(within(projects).getByRole("link", { name: "REQ-7 (opens in Jira)" })).toBeVisible();
  });
});
