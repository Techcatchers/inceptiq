// QA probes for the Jira intake UI (ADR 0011 §6): roles, the dry-run check, the picker's identity
// merge and double submit, the 30-s poll gate, and rows with missing fields.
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
import { accessKind } from "../helpers";
import { IntegrationsPage } from "./IntegrationsPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  vi.useRealTimers();
});

const PAGE = "/integrations/?connection=con_jira";
const integrations = [...INTEGRATIONS, JIRA_INTEGRATION];
const NO_FILTER = { ...JIRA, scope: { ...JIRA.scope, intake: null } };
const EDITOR = { role: "editor", user: "lena.brandt" } as const;
const WITH_GITHUB = PEOPLE.map((p) =>
  p.id === "per_lena.brandt" ? { ...p, identities: { github: "lena-gh" } } : p,
);

describe("roles", () => {
  it("shows an editor everything read-only: no filter edit, no picker, no disabled control", async () => {
    serve({
      connections: [AS_EDITOR(NO_FILTER)],
      integrations,
      held: HELD.map((h) => ({ ...h, reporter_account: null })),
      status: { user: EDITOR.user, role: EDITOR.role },
    });
    at(PAGE);
    renderApp(<IntegrationsPage />, EDITOR);
    expect(
      await screen.findByText(/An admin says who each reporter is: Sofia Lindqvist\./),
    ).toBeVisible();
    expect(screen.getByText(/^No filter\./)).toBeVisible();
    expect(screen.queryByRole("button", { name: /This is|Edit filter|Add a filter/ })).toBeNull();
    expect(screen.queryByRole("combobox")).toBeNull();
    for (const b of screen.queryAllByRole("button")) expect(b).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Check filter" })).toBeNull();
  });

  it("doesn't break for an admin when a row has no reporter account: no button, row still shown", async () => {
    serve({
      connections: [JIRA],
      integrations,
      held: HELD.map((h) => ({ ...h, reporter_account: null })),
    });
    at(PAGE);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("REQ-9")).toBeVisible();
    expect(screen.queryByRole("button", { name: /This is/ })).toBeNull();
  });

  it("copes with a held row whose reporter and summary are missing", async () => {
    const odd = HELD.slice(0, 1).map((h) => ({
      ...h,
      reporter_name: null,
      summary: "",
      held_since: null,
    }));
    serve({ connections: [JIRA], integrations, held: odd });
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    expect(
      await within(
        await screen.findByRole("list", { name: "Issues waiting for an owner" }),
      ).findByRole("listitem"),
    ).toHaveTextContent(/Reported by someone unknown in Jira/);
    await user.click(
      screen.getByRole("button", { name: "This is Who is this reporter in Commission FY27?" }),
    );
    expect(await screen.findByRole("dialog", { name: "This reporter in Jira is" })).toBeVisible();
  });
});

describe("the picker", () => {
  it("keeps the person's GitHub identity when it adds the Jira one", async () => {
    const patched: unknown[] = [];
    serve({ connections: [JIRA], integrations, held: HELD, people: WITH_GITHUB });
    server.use(
      http.patch("/api/people/:id", async ({ request }) => {
        patched.push(await request.json());
        return HttpResponse.json(WITH_GITHUB[1]);
      }),
    );
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: /Who is Lena B\./ }));
    await user.click(await screen.findByRole("option", { name: /Lena Brandt/ }));
    await user.click(screen.getByRole("button", { name: "This is Lena" }));
    await screen.findByText("Releasing at the next check");
    // The API merges identities per key: only Jira's is sent, and GitHub's stays on the server.
    expect(patched).toEqual([{ identities: { jira: "5f1a-lena" } }]);
  });

  it("says a person already linked to another Jira account will be replaced, and sends the new one", async () => {
    const linked = PEOPLE.map((p) =>
      p.id === "per_lena.brandt" ? { ...p, identities: { jira: "old", github: "lena-gh" } } : p,
    );
    const patched: unknown[] = [];
    serve({ connections: [JIRA], integrations, held: HELD, people: linked });
    server.use(
      http.patch("/api/people/:id", async ({ request }) => {
        patched.push(await request.json());
        return HttpResponse.json(linked[1]);
      }),
    );
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: /Who is Lena B\./ }));
    const option = await screen.findByRole("option", { name: /Lena Brandt/ });
    expect(option).toHaveTextContent("lena.brandt · linked to another Jira account");
    await user.click(option);
    await user.click(screen.getByRole("button", { name: "This is Lena" }));
    await screen.findByText("Releasing at the next check");
    expect(patched).toEqual([{ identities: { jira: "5f1a-lena" } }]);
  });

  it("sends one PATCH on a double submit", async () => {
    let n = 0;
    serve({ connections: [JIRA], integrations, held: HELD });
    server.use(
      http.patch("/api/people/:id", async () => {
        n += 1;
        await new Promise((r) => setTimeout(r, 150));
        return HttpResponse.json(PEOPLE[1]);
      }),
    );
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: /Who is Lena B\./ }));
    await user.click(await screen.findByRole("option", { name: /Lena Brandt/ }));
    const save = screen.getByRole("button", { name: "This is Lena" });
    await user.dblClick(save);
    await screen.findByText("Releasing at the next check");
    expect(n).toBe(1);
  });

  it("opens one row's picker at a time, and Esc returns focus to its button", async () => {
    serve({ connections: [JIRA], integrations, held: HELD });
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: /Who is Lena B\./ }));
    await screen.findByRole("dialog", { name: "Lena B. in Jira is" });
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    await user.click(screen.getByRole("button", { name: /Who is Dev Malhotra/ }));
    expect(await screen.findAllByRole("dialog")).toHaveLength(1);
    expect(screen.getByRole("dialog", { name: "Dev Malhotra in Jira is" })).toBeVisible();
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Who is Dev Malhotra/ })).toHaveFocus();
    });
  });
});

describe("Check filter on the connection page", () => {
  function puts(dry: () => Promise<Response> | Response) {
    const sent: { dry_run?: boolean; scope: { intake: { filter: string } | null } }[] = [];
    server.use(
      http.put("/api/projects/:pid/connections/:id", async ({ request }) => {
        const body = (await request.json()) as (typeof sent)[number];
        sent.push(body);
        if (body.dry_run) return dry();
        return HttpResponse.json({
          ...JIRA,
          scope: {
            ...body.scope,
            intake: body.scope.intake && { ...body.scope.intake, since: JIRA.created_at },
          },
        });
      }),
    );
    return sent;
  }
  const count = (n: number) => () =>
    HttpResponse.json({ ...JIRA, scope: { ...JIRA.scope, intake: { filter: "x", matches: n } } });

  it("is a dry run: nothing is stored, and Cancel leaves the saved filter", async () => {
    serve({ connections: [JIRA], integrations });
    const sent = puts(count(7));
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Edit filter" }));
    await user.click(screen.getByRole("button", { name: "Check filter" }));
    expect(await screen.findByText("7 issues match today.")).toBeVisible();
    expect(sent).toHaveLength(1);
    expect(sent[0]?.dry_run).toBe(true);
    expect(sent[0]?.scope.intake?.filter).toBe("labels = inceptiq AND statusCategory != Done");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByText("labels = inceptiq AND statusCategory != Done")).toBeVisible();
    expect(sent).toHaveLength(1);
  });

  it("clears the count when the text changes, and Save sends the edited text for real", async () => {
    serve({ connections: [JIRA], integrations });
    const sent = puts(count(7));
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Edit filter" }));
    await user.click(screen.getByRole("button", { name: "Check filter" }));
    await screen.findByText("7 issues match today.");
    await user.type(screen.getByRole("textbox", { name: "Filter (JQL)" }), " AND x = 1");
    expect(screen.queryByText("7 issues match today.")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Save filter" }));
    await screen.findByText("Filter saved. Issues updated from now on become requests.");
    expect(sent.at(-1)?.dry_run).toBeUndefined();
    expect(sent.at(-1)?.scope.intake?.filter).toMatch(/AND x = 1$/);
  });

  it("drops a check that finishes after the text changed", async () => {
    serve({ connections: [JIRA], integrations });
    puts(async () => {
      await new Promise((r) => setTimeout(r, 200));
      return count(7)();
    });
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Edit filter" }));
    await user.click(screen.getByRole("button", { name: "Check filter" }));
    expect(await screen.findByText("Checking with Jira…")).toBeVisible();
    await user.type(screen.getByRole("textbox", { name: "Filter (JQL)" }), " ");
    await new Promise((r) => setTimeout(r, 400));
    expect(screen.queryByText("7 issues match today.")).toBeNull();
  });

  it("says the check couldn't run on a network error, and Save still works", async () => {
    serve({ connections: [JIRA], integrations });
    puts(() => HttpResponse.error());
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Edit filter" }));
    await user.click(screen.getByRole("button", { name: "Check filter" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/^Couldn't check the filter: .+You can still save/);
    expect(screen.getByRole("textbox", { name: "Filter (JQL)" })).not.toHaveAttribute(
      "aria-invalid",
    );
    expect(screen.getByRole("button", { name: "Save filter" })).toBeEnabled();
  });

  it("sends one save on a double submit", async () => {
    serve({ connections: [JIRA], integrations });
    let n = 0;
    server.use(
      http.put("/api/projects/:pid/connections/:id", async () => {
        n += 1;
        await new Promise((r) => setTimeout(r, 150));
        return HttpResponse.json(JIRA);
      }),
    );
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Edit filter" }));
    await user.dblClick(screen.getByRole("button", { name: "Save filter" }));
    await screen.findByText(/Filter saved/);
    expect(n).toBe(1);
  });
});

describe("stored, not re-read", () => {
  it("lists a row with no CR link as plain text, and several rows each with their CR", async () => {
    const c = {
      ...JIRA,
      sync: {
        resources: {
          ...(JIRA.sync.resources as object),
          [REQ]: {
            status: "ok",
            finished_at: "2026-11-15T11:02:10Z",
            issues: 1,
            components: 0,
            stored: [
              { key: "REQ-7", cr_id: "CR-1042", at: "2026-11-15T10:58:00Z" },
              { key: "REQ-8", cr_id: null, at: "2026-11-15T10:59:00Z" },
            ],
          },
        },
      },
    };
    serve({ connections: [c], integrations });
    at(PAGE);
    renderApp(<IntegrationsPage />);
    const stored = await screen.findByRole("region", { name: "Changed in Jira, not re-read" });
    expect(within(stored).getAllByText("Not re-read")).toHaveLength(2);
    expect(within(stored).getAllByRole("link", { name: /^CR-/ })).toHaveLength(1);
    expect(within(stored).getByRole("link", { name: "REQ-8 (opens in Jira)" })).toBeVisible();
  });
});

describe("the 30-s re-fetch", () => {
  async function gets(connections: (typeof JIRA)[], ms: number) {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    serve({ connections, integrations });
    let n = 0;
    server.use(
      http.get("/api/projects/:pid/connections", () => {
        n += 1;
        return HttpResponse.json(connections);
      }),
    );
    at(PAGE);
    renderApp(<IntegrationsPage />);
    await screen.findByRole("heading", { level: 1 });
    // The page's two first reads (the admin's re-check and the banner's) settle first.
    await act(() => vi.advanceTimersByTimeAsync(1_000));
    const first = n;
    await act(() => vi.advanceTimersByTimeAsync(ms));
    return n - first;
  }

  it("re-reads a project with a Jira connection every 30 s", async () => {
    expect(await gets([JIRA], 31_000)).toBe(1);
  });

  it("doesn't poll a GitHub-only project", async () => {
    const gh = (await import("@/test/fixtures")).CONNECTION;
    expect(await gets([gh], 95_000)).toBe(0);
  });
});

describe("accessKind", () => {
  it("leaves GitHub and Anaplan labels as they were", () => {
    expect(accessKind(["contents:read", "metadata:read"])).toBe("read-only");
    expect(accessKind(["contents:write"])).toBe("can write");
    expect(accessKind(["openid", "profile", "email", "offline_access"])).toBe("read-only");
    expect(accessKind([])).toBe("read-only");
  });
  it("treats a write or manage scope on Atlassian as writing", () => {
    expect(accessKind(["read:jira-work", "manage:jira-project"])).toBe("can write");
    expect(accessKind(["write:jira-work"])).toBe("can write");
  });
});
