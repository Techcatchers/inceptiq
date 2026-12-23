// Connecting Jira (ADR 0011 §6): projects grouped by site, the
// optional "Make CRs from" filter with its dry-run check, a refused filter on save, and the done facts.
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  DISP,
  INTEGRATIONS,
  JIRA,
  JIRA_FILTER,
  JIRA_INTEGRATION,
  JIRA_TWO_SITES,
  REQ,
} from "@/test/fixtures";
import { serve, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { IntegrationsPage } from "./IntegrationsPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.push.mockClear();
});

const FRESH = {
  ...JIRA,
  enabled: false,
  scope: { all: false, resources: [REQ, DISP], intake: null },
  sync: {},
};
const SCOPE = "/integrations/?connect=jira&project=prj_comp";
const REFUSED = "Field 'statuss' does not exist.";
const integrations = [...INTEGRATIONS, JIRA_INTEGRATION];

/** PUT answers: a dry run with the match count (or a refusal), a save with the stored row. */
function answer({ dry, save }: { dry?: number | string; save?: string }) {
  const sent: { dry_run?: boolean; scope: unknown }[] = [];
  server.use(
    http.put("/api/projects/:pid/connections/:id", async ({ request }) => {
      const body = (await request.json()) as { dry_run?: boolean; scope: object };
      sent.push(body);
      const refused = body.dry_run ? dry : save;
      if (typeof refused === "string") {
        return HttpResponse.json({ type: "filter_refused", detail: refused }, { status: 422 });
      }
      const scope = { ...body.scope, intake: { filter: JIRA_FILTER, matches: dry ?? 12 } };
      return HttpResponse.json({ ...JIRA, scope });
    }),
  );
  return sent;
}

describe("Connect Jira: the scope step", () => {
  it("groups projects by site with their keys, and starts with an empty, optional filter", async () => {
    serve({ connections: [FRESH], integrations });
    at(SCOPE);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "Which projects does Commission FY27 use?" }),
    ).toBeVisible();
    expect(screen.getByText("3 projects on 1 site")).toBeVisible();
    expect(screen.getByText("Site").nextElementSibling).toHaveTextContent("kestrel.atlassian.net");
    expect(screen.getByText("Wrong account or site?")).toBeVisible();
    const site = screen.getByRole("group", { name: "kestrel.atlassian.net" });
    expect(within(site).getByRole("checkbox", { name: "Change requests" })).toBeChecked();
    expect(within(site).getByRole("checkbox", { name: "Website" })).not.toBeChecked();
    expect(within(site).getByText("REQ")).toHaveAttribute("translate", "no");
    const filter = screen.getByRole("textbox", { name: /Make CRs from/ });
    expect(filter).toHaveValue("");
    expect(filter).toHaveAttribute("translate", "no");
    expect(screen.getByText("Optional")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Check filter" })).not.toBeInTheDocument();
  });

  it("checks a filter without saving it, and says how many issues match", async () => {
    serve({ connections: [FRESH], integrations });
    const sent = answer({ dry: 12 });
    at(SCOPE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.type(await screen.findByRole("textbox", { name: /Make CRs from/ }), JIRA_FILTER);
    await user.click(screen.getByRole("button", { name: "Check filter" }));
    expect(await screen.findByText("12 issues match today.")).toBeVisible();
    expect(screen.getByText(/They stay context; only issues created or updated/)).toBeVisible();
    expect(sent[0]).toMatchObject({ dry_run: true, scope: { intake: { filter: JIRA_FILTER } } });
    // Typing again clears the result.
    await user.type(screen.getByRole("textbox", { name: /Make CRs from/ }), " ");
    expect(screen.queryByText("12 issues match today.")).not.toBeInTheDocument();
  });

  it("shows Jira's own words when it refuses the filter, and the field is invalid", async () => {
    serve({ connections: [FRESH], integrations });
    answer({ dry: REFUSED });
    at(SCOPE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    const filter = await screen.findByRole("textbox", { name: /Make CRs from/ });
    await user.type(filter, "statuss = Done");
    await user.click(screen.getByRole("button", { name: "Check filter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Jira says: Field 'statuss' does not exist.",
    );
    expect(filter).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("button", { name: "Use 2 projects" })).toBeEnabled();
  });

  it("says when the check couldn't run, and that saving checks it again", async () => {
    serve({ connections: [FRESH], integrations });
    server.use(
      http.put("/api/projects/:pid/connections/:id", () =>
        HttpResponse.json({ detail: "Jira didn't answer in time." }, { status: 502 }),
      ),
    );
    at(SCOPE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.type(await screen.findByRole("textbox", { name: /Make CRs from/ }), "x = 1");
    await user.click(screen.getByRole("button", { name: "Check filter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Couldn't check the filter: Jira didn't answer in time. You can still save; it's checked again then.",
    );
    expect(screen.getByRole("textbox", { name: /Make CRs from/ })).not.toHaveAttribute(
      "aria-invalid",
    );
  });

  it("keeps everything when the save is refused, and moves focus to the filter", async () => {
    serve({ connections: [FRESH], integrations });
    const sent = answer({ save: REFUSED });
    at(SCOPE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    const filter = await screen.findByRole("textbox", { name: /Make CRs from/ });
    await user.type(filter, "statuss = Done");
    await user.click(screen.getByRole("button", { name: "Use 2 projects" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Jira says: Field 'statuss' does not exist. Nothing was saved.",
    );
    expect(filter).toHaveFocus();
    expect(filter).toHaveValue("statuss = Done");
    expect(screen.queryByText(/weren't saved/)).not.toBeInTheDocument();
    expect(nav.push).not.toHaveBeenCalled();
    expect(sent[0]).toEqual({
      scope: { all: false, resources: [REQ, DISP], intake: { filter: "statuss = Done" } },
      enabled: true,
    });
  });

  it("saves the projects with no rule when the filter is empty", async () => {
    serve({ connections: [FRESH], integrations });
    const sent = answer({});
    at(SCOPE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Use 2 projects" }));
    await waitFor(() => {
      expect(nav.push).toHaveBeenCalledWith("/integrations/?connect=jira&step=done");
    });
    expect(sent[0]?.scope).toEqual({ all: false, resources: [REQ, DISP], intake: null });
  });

  it("lists two sites, each a group, and the account reads Sites", async () => {
    serve({ connections: [{ ...JIRA_TWO_SITES, ...pick(FRESH) }], integrations });
    at(SCOPE);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("5 projects on 2 sites")).toBeVisible();
    expect(screen.getByRole("group", { name: "kestrel-sandbox.atlassian.net" })).toBeVisible();
    expect(screen.getByText("Sites").nextElementSibling).toHaveTextContent(
      "kestrel.atlassian.net, kestrel-sandbox.atlassian.net",
    );
  });
});

function pick({ enabled, scope, sync }: typeof FRESH) {
  return { enabled, scope, sync };
}

describe("Connect Jira: connected", () => {
  it("lists each project with its counts, the filter, and how often Jira is checked", async () => {
    serve({ connections: [JIRA], integrations });
    at("/integrations/?connect=jira&step=done");
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "Jira is connected to Commission FY27" }),
    ).toBeVisible();
    expect(screen.getByText(/142\sissues · 3\scomponents/)).toBeVisible();
    expect(screen.getByText("Make CRs from").nextElementSibling).toHaveTextContent(
      /labels = inceptiq AND statusCategory != DoneIssues created or updated from \d\d:41 on\. 12 match today and stay context until they change\./,
    );
    expect(screen.getByText("Done. Jira is checked for changes every 30 s.")).toBeVisible();
  });

  it("follows background ticks quietly: the last read, never Reading…, and no live-region change", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let c = JIRA;
    serve({ connections: [JIRA], integrations });
    server.use(http.get("/api/projects/:pid/connections", () => HttpResponse.json([c])));
    at("/integrations/?connect=jira&step=done");
    renderApp(<IntegrationsPage />);
    const heading = await screen.findByRole("heading", {
      name: "Jira is connected to Commission FY27",
    });
    const status = within(heading.parentElement as HTMLElement).getByRole("status");
    const said = status.textContent;
    expect(said).toMatch(/^Connected · \d\d:02$/);
    // A tick read REQ again: a later finish, no running read in between.
    const later = new Date().toISOString();
    c = {
      ...JIRA,
      sync: {
        resources: {
          ...(JIRA.sync.resources as object),
          [REQ]: { status: "ok", finished_at: later, issues: 143, components: 3 },
        },
      },
    };
    await act(() => vi.advanceTimersByTimeAsync(31_000));
    expect(await screen.findByText(/143\sissues/)).toBeVisible();
    expect(screen.queryByText(/Reading/)).toBeNull();
    expect(status.textContent).toBe(said);
    vi.useRealTimers();
  });

  it("hides Check filter until a project is picked", async () => {
    serve({ connections: [FRESH], integrations });
    at(SCOPE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.type(await screen.findByRole("textbox", { name: /Make CRs from/ }), "x = 1");
    expect(screen.getByRole("button", { name: "Check filter" })).toBeVisible();
    await user.click(screen.getByRole("checkbox", { name: "kestrel.atlassian.net" }));
    await user.click(screen.getByRole("checkbox", { name: "kestrel.atlassian.net" }));
    expect(screen.getByRole("button", { name: "Use 0 projects" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Check filter" })).toBeNull();
  });

  it("says the projects are read for context only when there's no filter", async () => {
    serve({ connections: [{ ...JIRA, scope: { ...JIRA.scope, intake: null } }], integrations });
    at("/integrations/?connect=jira&step=done");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("None: read for context only")).toBeVisible();
  });
});

describe("The Jira tile", () => {
  it("is ready to connect, and says webhooks and writeback come later, with no check", async () => {
    serve({ connections: [], integrations });
    at("/integrations/");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("link", { name: "Connect Jira" })).toHaveAttribute(
      "href",
      "/integrations/?connect=jira&step=signin",
    );
    const jira = screen.getByLabelText("Jira capabilities");
    const value = (name: string) => within(jira).getByText(name).nextElementSibling;
    expect(value("Transactions")).toHaveTextContent("Issues");
    expect(value("Transactions")?.querySelector("svg")).not.toBeNull();
    expect(value("Webhooks")).toHaveTextContent("Later");
    expect(value("Webhooks")?.querySelector("svg")).toBeNull();
    expect(value("Writeback")).toHaveTextContent("Later");
    expect(value("Writeback")).toHaveClass("text-ink-subtle");
  });
});
