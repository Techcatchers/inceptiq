import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { AS_EDITOR, CONNECTION, ENDED, INTEGRATIONS } from "@/test/fixtures";
import { serve, server } from "@/test/msw";
import { at } from "@/test/navigation";
import { leaveFor } from "@/lib/navigate";
import type * as Navigate from "@/lib/navigate";
import { renderApp } from "@/test/render";
import { IntegrationsPage } from "./IntegrationsPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);
vi.mock("@/lib/navigate", async (importOriginal) => ({
  ...(await importOriginal<typeof Navigate>()),
  leaveFor: vi.fn(),
}));

// The rows show "Today" for a connection made today, so pin the clock after the fixtures'
// 12 Nov (CI ran on 12 Nov UTC and read "Today"). Only Date is faked, so async waits still run.
beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-11-20T12:00:00Z"));
});
afterAll(() => {
  vi.useRealTimers();
});

afterEach(() => {
  window.history.replaceState(null, "", "/");
  window.sessionStorage.clear();
  vi.mocked(leaveFor).mockClear();
});

const tile = async (name: string) =>
  (await screen.findAllByRole("heading", { name, level: 3 }))[0]?.closest("li") as HTMLElement;

describe("Integrations overview", () => {
  it("lists the project's connections: who it reads as, health, uses, Manage", async () => {
    at("/integrations/");
    renderApp(<IntegrationsPage />);
    const table = await screen.findByRole("table", {
      name: "Integrations connected to Commission FY27",
    });
    expect(within(table).getByText("sofia-kestrel · on kestrel-co")).toBeInTheDocument();
    expect(within(table).getByText("Healthy")).toBeInTheDocument();
    expect(within(table).getByText("2 repos")).toBeInTheDocument();
    expect(await within(table).findByText("by Sofia Lindqvist · 12 Nov")).toBeInTheDocument();
    expect(within(table).getByRole("link", { name: "Manage GitHub" })).toHaveAttribute(
      "href",
      "/integrations/?connection=con_github",
    );
    expect(screen.getByText("1 connected")).toBeInTheDocument();
  });

  it("says how to start, and every tile reads Connect", async () => {
    serve({ connections: [] });
    at("/integrations/");
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByText(/Connect GitHub, Azure DevOps, Anaplan, Jira or Database below/),
    ).toBeInTheDocument();
    expect(screen.getByText("Nothing connected yet")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Connect GitHub" })).toHaveAttribute(
      "href",
      "/integrations/?connect=github&step=signin",
    );
    expect(screen.getByRole("link", { name: "Connect Anaplan" })).toHaveAttribute(
      "href",
      "/integrations/?connect=anaplan&step=signin",
    );
    // Jira connects too, once this deployment enables its plugin.
    const jira = screen.getByRole("button", { name: "Connect Jira" });
    expect(jira).toBeDisabled();
    expect(jira).toHaveAccessibleDescription("Not enabled in this deployment");
    expect(screen.getAllByText("Coming soon")).toHaveLength(2);
    expect(
      screen.getByText("GitHub, Azure DevOps, Anaplan, Jira and Database connect today.", {
        exact: false,
      }),
    ).toBeVisible();
  });

  it("offers admins Reconnect where a sign-in ended, and remembers the page", async () => {
    serve({ connections: [ENDED] });
    server.use(
      http.post("/api/projects/:pid/connections/:id/refresh", () =>
        HttpResponse.json({ type: "reconnect_needed", detail: "Reconnect it." }, { status: 409 }),
      ),
    );
    at("/integrations/");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    const github = await tile("GitHub");
    expect(await within(github).findByText("Needs reconnecting")).toBeInTheDocument();
    await user.click(within(github).getByRole("button", { name: "Reconnect GitHub" }));
    expect(leaveFor).toHaveBeenCalled();
    expect(window.sessionStorage.getItem("iq_connect_return")).toBe("/");
  });

  it("gives editors the read-only store, and who to ask", async () => {
    serve({
      status: { user: "aisha.karim", role: "editor" },
      connections: [AS_EDITOR(CONNECTION)],
    });
    at("/integrations/");
    renderApp(<IntegrationsPage />, { role: "editor", user: "aisha.karim" });
    expect(
      await screen.findByText(/Only admins connect\. Ask Sofia Lindqvist to connect anything/),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View GitHub" })).toBeInTheDocument();
    expect(screen.getByText("Shown to admins")).toBeInTheDocument();
    const anaplan = await tile("Anaplan");
    expect(
      within(anaplan).getByRole("button", { name: "Connect Anaplan" }),
    ).toHaveAccessibleDescription("Admins connect");
    expect(within(await tile("GitHub")).getByText("Connected")).toBeInTheDocument();
  });

  it("says when a plugin isn't enabled in this deployment", async () => {
    serve({ connections: [], integrations: INTEGRATIONS.slice(0, 1) });
    at("/integrations/");
    renderApp(<IntegrationsPage />);
    const anaplan = await tile("Anaplan");
    expect(
      await within(anaplan).findByRole("button", { name: "Connect Anaplan" }),
    ).toHaveAccessibleDescription("Not enabled in this deployment");
  });

  it("keeps the project's connections when the store fails", async () => {
    serve({ integrations: "fail" });
    at("/integrations/");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("The store didn't load")).toBeInTheDocument();
    expect(
      screen.getByRole("table", { name: "Integrations connected to Commission FY27" }),
    ).toBeVisible();
  });

  it("says when the project's connections fail", async () => {
    server.use(
      http.get("/api/projects/:pid/connections", () =>
        HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 }),
      ),
    );
    at("/integrations/");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("What this project uses didn't load")).toBeInTheDocument();
    expect(screen.getByText("The database is unavailable.")).toBeInTheDocument();
  });

  it("filters the store by category, in the URL", async () => {
    at("/integrations/");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("radio", { name: /Planning/ }));
    expect(window.location.search).toBe("?filter=planning");
  });

  it("shows no projects yet as the empty state", async () => {
    serve({ projects: [] });
    at("/integrations/");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
  });
});
