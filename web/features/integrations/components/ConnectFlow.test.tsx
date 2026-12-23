import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ANAPLAN, CONNECTION, FRESH } from "@/test/fixtures";
import { serve, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { leaveFor } from "@/lib/navigate";
import type * as Navigate from "@/lib/navigate";
import { renderApp } from "@/test/render";
import { IntegrationsPage } from "./IntegrationsPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);
vi.mock("@/lib/navigate", async (importOriginal) => ({
  ...(await importOriginal<typeof Navigate>()),
  leaveFor: vi.fn(),
}));

afterEach(() => {
  nav.push.mockClear();
  nav.replace.mockClear();
  vi.mocked(leaveFor).mockClear();
  window.sessionStorage.clear();
  window.localStorage.clear();
});

const RETURN = "/integrations/?connect=github&project=prj_comp";

describe("Connect GitHub", () => {
  it("runs the same three steps as every plugin: sign in, account and repos, connected", async () => {
    serve({ connections: [] });
    at("/integrations/?connect=github&step=signin");
    const user = userEvent.setup();
    const { unmount } = renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("heading", { name: "Sign in with GitHub" })).toHaveFocus();
    const steps = screen.getByRole("list", { name: "Connect GitHub, 3 steps" });
    expect(
      within(steps)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual([
      expect.stringContaining("Sign in with GitHub"),
      expect.stringContaining("Repos for Commission FY27"),
      expect.stringContaining("Connected"),
    ]);
    expect(screen.getByText(/Read-only: INCEPTIQ reads the repos you pick/)).toBeVisible();
    // GitHub's install hop is part of signing in, not a step of its own.
    expect(
      screen.getByText(/You'll pick repositories on GitHub\. If INCEPTIQ is already installed/),
    ).toBeVisible();
    expect(screen.getByText(/sign in with the account the project should read as/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Sign in with GitHub" }));
    // The button says it, with no copy beside it; a hidden status announces it.
    const opening = await screen.findByRole("button", { name: "Opening GitHub…" });
    expect(opening).toHaveAttribute("data-pending", "true");
    expect(screen.getByText("Opening GitHub…", { selector: '[role="status"]' })).toHaveClass(
      "sr-only",
    );
    expect(screen.queryByRole("button", { name: "Sign in with GitHub" })).not.toBeInTheDocument();
    expect(leaveFor).toHaveBeenCalledWith("https://github.com/login/oauth/authorize?state=s");
    // A first connect remembers no page to come back to: the callback lands on the scope step.
    expect(window.sessionStorage.getItem("iq_connect_return")).toBeNull();
    unmount();

    serve({ connections: [FRESH] });
    at(RETURN);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "Connected as sofia-kestrel · on kestrel-co" }),
    ).toBeInTheDocument();
    expect(screen.getByText("GitHub account").nextElementSibling).toHaveTextContent(
      "sofia-kestrel",
    );
    expect(screen.getByText("Installed on").nextElementSibling).toHaveTextContent("kestrel-co");
    expect(screen.getByText("Wrong account?")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in again" })).toBeInTheDocument();
    expect(screen.getByText("Repos for Commission FY27").closest("li")).toHaveAttribute(
      "aria-current",
      "step",
    );
  });

  it("refuses to leave for anything but an https: URL, and says so", async () => {
    server.use(
      http.post("/api/projects/:pid/integrations/:plugin/connect", () =>
        HttpResponse.json({ redirect_url: "http://github.example/authorize" }),
      ),
    );
    at("/integrations/?connect=github&step=signin");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Sign in with GitHub" }));
    expect(await screen.findByText(/GitHub couldn't be opened/)).toBeInTheDocument();
    expect(leaveFor).not.toHaveBeenCalled();
    // The label is back, and the button works again.
    expect(screen.getByRole("button", { name: "Sign in with GitHub" })).not.toHaveAttribute(
      "data-pending",
    );
    expect(screen.queryByText(/Opening GitHub/)).not.toBeInTheDocument();
  });

  it("asks which repos the project uses, then saves, switches on and checks", async () => {
    serve({ connections: [FRESH] });
    const sent: unknown[] = [];
    server.use(
      http.put("/api/projects/:pid/connections/:id", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ ...CONNECTION });
      }),
    );
    at(RETURN);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    const heading = await screen.findByRole("heading", {
      name: "Which repos does Commission FY27 use?",
    });
    expect(heading).toHaveFocus();
    expect(screen.getByText("3 repos")).toBeInTheDocument();
    expect(screen.getByText("Repos for Commission FY27").closest("li")).toHaveAttribute(
      "aria-current",
      "step",
    );
    const use = screen.getByRole("button", { name: "Use 0 repos" });
    expect(use).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: "kestrel-co/comp-sync" }));
    await user.click(screen.getByRole("checkbox", { name: "kestrel-co/erpnext" }));
    await user.click(screen.getByRole("button", { name: "Use 2 repos" }));
    await waitFor(() => {
      expect(nav.push).toHaveBeenCalledWith("/integrations/?connect=github&step=done");
    });
    expect(sent).toEqual([
      {
        scope: { all: false, resources: ["kestrel-co/comp-sync", "kestrel-co/erpnext"] },
        enabled: true,
      },
    ]);
  });

  it("reads a new connection's repos on arrival, before anything is chosen", async () => {
    // Stored straight after the sign-in: no check has read what was granted yet.
    serve({ connections: [{ ...FRESH, resources: [], resources_at: null }] });
    server.use(
      http.post("/api/projects/:pid/connections/:id/refresh", () => HttpResponse.json(FRESH)),
    );
    at(RETURN);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("checkbox", { name: "kestrel-co/erpnext" })).toBeInTheDocument();
  });

  it("can follow everything GitHub grants", async () => {
    serve({ connections: [FRESH] });
    at(RETURN);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("radio", { name: /All 3, and any granted later/ }));
    expect(screen.getByRole("checkbox", { name: "kestrel-co/hrms" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Use 3 repos" })).toBeEnabled();
  });

  it("stays on the repos when the health check behind them fails", async () => {
    serve({ connections: [FRESH] });
    server.use(
      http.post("/api/projects/:pid/connections/:id/refresh", () =>
        HttpResponse.json({ ...CONNECTION, health: "failed", health_detail: "No installation." }),
      ),
    );
    at(RETURN);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("checkbox", { name: "kestrel-co/erpnext" }));
    await user.click(screen.getByRole("button", { name: "Use 1 repo" }));
    expect(await screen.findByText("GitHub didn't pass its check")).toBeInTheDocument();
    expect(screen.getByText(/No installation\./)).toBeInTheDocument();
    expect(nav.push).not.toHaveBeenCalled();
  });

  it("asks to sign in again when the sign-in already ended", async () => {
    serve({ connections: [FRESH] });
    server.use(
      http.post("/api/projects/:pid/connections/:id/refresh", () =>
        HttpResponse.json(
          { type: "reconnect_needed", detail: "An admin must reconnect it." },
          { status: 409 },
        ),
      ),
    );
    at(RETURN);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("checkbox", { name: "kestrel-co/erpnext" }));
    await user.click(screen.getByRole("button", { name: "Use 1 repo" }));
    const ended = (await screen.findByText("The GitHub sign-in has already ended")).closest(
      '[role="alert"]',
    );
    expect(ended).not.toBeNull();
    expect(
      // GitHub's opens its install page, where the repositories are chosen: the button says so.
      within(ended as HTMLElement).getByRole("button", { name: "Choose repositories on GitHub" }),
    ).toBeVisible();
  });

  it("goes straight back after a reconnect, which keeps its scope", async () => {
    window.sessionStorage.setItem("iq_connect_return", "/?from=home");
    at(RETURN);
    renderApp(<IntegrationsPage />);
    await waitFor(() => {
      expect(nav.replace).toHaveBeenCalledWith("/?from=home");
    });
    expect(window.sessionStorage.getItem("iq_connect_return")).toBeNull();
  });

  it("says when the account can't read any repos; Sign in again is the account card's", async () => {
    serve({ connections: [{ ...FRESH, resources: [] }] });
    at(RETURN);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("This account can't read any repos")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Grant repos on GitHub" })).toHaveAttribute(
      "href",
      "https://github.com/apps/inceptiq-dev/installations/new",
    );
    const again = screen.getAllByRole("button", { name: "Sign in again" });
    expect(again).toHaveLength(1); // the account card's, right above
    await user.click(again[0] as HTMLElement);
    await waitFor(() => {
      expect(leaveFor).toHaveBeenCalled();
    });
  });

  it("offers Connect when nothing came back yet", async () => {
    serve({ connections: [] });
    at("/integrations/?connect=github&step=scope");
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByText("GitHub isn't connected to Commission FY27 yet"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Connect GitHub" })).toBeInTheDocument();
  });

  it("says what's true once connected, for everyone in the project", async () => {
    at("/integrations/?connect=github&step=done");
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "GitHub is connected to Commission FY27" }),
    ).toHaveFocus();
    expect(screen.getByText("Installed on").nextElementSibling).toHaveTextContent("kestrel-co");
    expect(screen.queryByText("Tenant")).not.toBeInTheDocument();
    expect(screen.getByText(/Refreshes automatically/)).toBeInTheDocument();
    expect(screen.queryByText(/hour|expires/i)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View the connection" })).toHaveAttribute(
      "href",
      "/integrations/?connection=con_github",
    );
    expect(screen.getByRole("link", { name: "Describe a change" })).toHaveAttribute("href", "/");
  });

  it.each([
    ["denied", "You declined on GitHub", "Try again on GitHub"],
    ["state", "The sign-in couldn't finish", "Start again"],
    ["unverified", "The sign-in couldn't finish", "Start again"],
    ["not_installed", "INCEPTIQ isn't installed where you can reach it", "Start again"],
  ])("explains error=%s and starts again", async (code, title, retry) => {
    at(`${RETURN}&error=${code}`);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("heading", { name: title })).toHaveFocus();
    expect(screen.getByText("Sign in with GitHub").closest("li")).toHaveTextContent("failed");
    await user.click(screen.getByRole("button", { name: retry }));
    await waitFor(() => {
      expect(leaveFor).toHaveBeenCalled();
    });
  });

  it("waits for an owner, with a note to copy", async () => {
    at(`${RETURN}&error=pending`);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "Waiting for an owner on GitHub" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Approval pending")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy a note for an owner" })).toBeInTheDocument();
  });

  it("is for admins only", async () => {
    at(RETURN);
    renderApp(<IntegrationsPage />, { role: "editor", user: "aisha.karim" });
    expect(await screen.findByText("Only admins connect integrations")).toBeInTheDocument();
  });

  it("needs a project first", async () => {
    serve({ projects: [] });
    at(RETURN);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("Create a project first")).toBeInTheDocument();
  });
});

describe("Connect GitHub — account card variants", () => {
  it("says where is unknown for a row stored before GitHub sent it, until a reconnect", async () => {
    serve({ connections: [{ ...FRESH, tenant: null }] });
    at(RETURN);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "Connected as sofia-kestrel" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/didn't say where INCEPTIQ is installed/)).toBeInTheDocument();
  });

  it("shows tenant directly when the new connection sets it (new mapping.py path)", async () => {
    // The GitHub plugin sets tenant to the accounts the app is installed on; it's the only source.
    serve({ connections: [{ ...FRESH, tenant: "kestrel-co" }] });
    at(RETURN);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "Connected as sofia-kestrel · on kestrel-co" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Installed on").nextElementSibling).toHaveTextContent("kestrel-co");
  });

  it("shows a two-account tenant without truncation (kestrel-co, kestrel-labs)", async () => {
    serve({ connections: [{ ...FRESH, tenant: "kestrel-co, kestrel-labs" }] });
    at(RETURN);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", {
        name: "Connected as sofia-kestrel · on kestrel-co, kestrel-labs",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Installed on").nextElementSibling).toHaveTextContent(
      "kestrel-co, kestrel-labs",
    );
  });
});

describe("Connect Anaplan", () => {
  it("says what the sign-in grants, then leaves for Anaplan", async () => {
    at("/integrations/?connect=anaplan&step=signin");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("heading", { name: "Sign in with Anaplan" })).toHaveFocus();
    expect(screen.getByText(/sign in with the account the project should read as/)).toBeVisible();
    expect(screen.queryByText(/code/i)).not.toBeInTheDocument(); // the device grant is parked
    await user.click(screen.getByRole("button", { name: "Sign in with Anaplan" }));
    await waitFor(() => {
      expect(leaveFor).toHaveBeenCalled();
    });
  });

  it("shows who signed in, then the models by workspace, the sandbox picked", async () => {
    serve({ connections: [ANAPLAN] });
    at("/integrations/?connect=anaplan&project=prj_comp");
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", {
        name: "Connected as sofia.lindqvist@kestrel.example · tenant Kestrel Components",
      }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in again" })).toBeInTheDocument();
    const sandbox = screen.getByRole("group", { name: "Kestrel Sandbox" });
    expect(within(sandbox).getByText(/recommended/)).toBeInTheDocument();
    expect(within(sandbox).getByRole("checkbox", { name: "Comp Plan (sandbox)" })).toBeChecked();
    expect(screen.getByText("4 models in 2 workspaces")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Use 2 models" })).toBeEnabled();
  });

  it("warns when Anaplan didn't say which tenant it is", async () => {
    serve({ connections: [{ ...ANAPLAN, tenant: null }] });
    at("/integrations/?connect=anaplan&project=prj_comp");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText(/didn't say which tenant this is/)).toBeInTheDocument();
  });

  it("ticks a whole workspace at once", async () => {
    serve({ connections: [ANAPLAN] });
    at("/integrations/?connect=anaplan&project=prj_comp");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    const planning = await screen.findByRole("group", { name: "Kestrel Planning" });
    await user.click(within(planning).getByRole("checkbox", { name: "Kestrel Planning" }));
    expect(within(planning).getByRole("checkbox", { name: "Opex" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Use 4 models" })).toBeEnabled();
  });

  it("says when the account can't read any models", async () => {
    serve({ connections: [{ ...ANAPLAN, resources: [] }] });
    at("/integrations/?connect=anaplan&project=prj_comp");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("This account can't read any models")).toBeInTheDocument();
  });

  it("explains a declined sign-in", async () => {
    at("/integrations/?connect=anaplan&project=prj_comp&error=denied");
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "You declined on Anaplan" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Sign in with Anaplan").closest("li")).toHaveTextContent("failed");
  });

  it("never offers 'All' for Anaplan (ADR 0006 §8: a planning token can read colleagues' models)", async () => {
    serve({ connections: [ANAPLAN] });
    at("/integrations/?connect=anaplan&project=prj_comp");
    renderApp(<IntegrationsPage />);
    await screen.findByRole("heading", { name: /Which models does/ });
    expect(screen.queryByRole("radio", { name: /All/ })).not.toBeInTheDocument();
  });
});

describe("Connect flow — OAuth return path edge cases", () => {
  it("?step=signin without &project stays at sign-in, never jumps to scope", async () => {
    serve({ connections: [] });
    at("/integrations/?connect=github&step=signin");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("heading", { name: "Sign in with GitHub" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Which repos/ })).not.toBeInTheDocument();
  });

  it("?connect=github without &project (bare connect link) starts at sign-in", async () => {
    serve({ connections: [] });
    at("/integrations/?connect=github");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("heading", { name: "Sign in with GitHub" })).toBeInTheDocument();
  });

  it("?error=… always puts the step back to sign-in, even when &project is present", async () => {
    at(`${RETURN}&error=state`);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "The sign-in couldn't finish" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Sign in with GitHub").closest("li")).toHaveTextContent("failed");
    expect(screen.queryByRole("heading", { name: /Which repos/ })).not.toBeInTheDocument();
  });

  it("Back from scope to sign-in: re-rendering at step=signin shows sign-in, not scope", async () => {
    // Simulates the browser's Back button: the URL reverts to the sign-in step.
    serve({ connections: [] });
    at("/integrations/?connect=github&step=signin");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("heading", { name: "Sign in with GitHub" })).toBeInTheDocument();
    expect(screen.getByText("Repos for Commission FY27").closest("li")).not.toHaveAttribute(
      "aria-current",
      "step",
    );
  });
});
