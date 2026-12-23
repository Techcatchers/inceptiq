import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AS_EDITOR, CONNECTION, ENDED } from "@/test/fixtures";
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
  vi.mocked(leaveFor).mockClear();
  window.localStorage.clear();
  window.sessionStorage.clear();
});

const PAGE = "/integrations/?connection=con_github";
const EDITOR = { role: "editor", user: "aisha.karim" } as const;
const VIEWER = { role: "viewer", user: "marcus.delaney" } as const;
const FAILED = { ...CONNECTION, health: "failed" as const, health_detail: "No installation left." };

function reconnectNeeded() {
  server.use(
    http.post("/api/projects/:pid/connections/:id/refresh", () =>
      HttpResponse.json({ type: "reconnect_needed", detail: "Reconnect it." }, { status: 409 }),
    ),
  );
}

describe("The connection", () => {
  it("says who connected it and how it is, with no token times", async () => {
    at(PAGE);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("heading", { name: "GitHub Healthy", level: 1 })).toBeVisible();
    expect(await screen.findByText(/by Sofia Lindqvist/)).toHaveTextContent(
      "Connected as sofia-kestrel · on kestrel-co by Sofia Lindqvist on 12 Nov 2026 · used by everyone in Commission FY27",
    );
    expect(screen.getByText("Refreshes automatically")).toBeInTheDocument();
    expect(screen.queryByText(/expires|1 hour|token/i)).not.toBeInTheDocument();
    const repos = screen.getByRole("list", { name: "repos Commission FY27 uses" });
    expect(within(repos).getAllByText("Up to date")).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Change repos" })).toHaveAttribute(
      "href",
      "/integrations/?connect=github&step=scope",
    );
    expect(screen.getByRole("button", { name: "Disconnect" })).toBeInTheDocument();
  });

  it("asks admins to reconnect when the sign-in ended, and comes back here", async () => {
    serve({ connections: [ENDED] });
    reconnectNeeded();
    at(PAGE);
    window.history.replaceState(null, "", PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("GitHub needs reconnecting")).toBeInTheDocument();
    expect(screen.getByText("Ended")).toBeInTheDocument();
    expect(screen.getAllByText("Out of date")).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Reconnect GitHub" }));
    await waitFor(() => {
      expect(leaveFor).toHaveBeenCalled();
    });
    expect(window.sessionStorage.getItem("iq_connect_return")).toBe(PAGE);
    window.history.replaceState(null, "", "/");
  });

  it("lets everyone else ask an admin, and says so only from what the API recorded", async () => {
    serve({ status: { user: "aisha.karim", role: "editor" }, connections: [AS_EDITOR(ENDED)] });
    let posted = 0;
    server.events.on("request:start", ({ request }) => {
      if (request.method === "POST" && request.url.endsWith("/reconnect-request")) posted += 1;
    });
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />, EDITOR);
    expect(
      await screen.findByText(/only admins change it\. Admin: Sofia Lindqvist\./),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reconnect GitHub" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Disconnect" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Change repos" })).not.toBeInTheDocument();
    expect(screen.queryByText(/You asked/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ask an admin to reconnect" }));
    expect(await screen.findByText(/You asked Sofia Lindqvist at/)).toBeInTheDocument();
    expect(posted).toBe(1);
    // Nothing of the request is kept in the browser (only the project choice is).
    expect(Object.keys(window.localStorage).filter((k) => !k.startsWith("iq_project:"))).toEqual(
      [],
    );
    server.events.removeAllListeners();
  });

  it("says who else asked, to editors and admins alike", async () => {
    const asked = {
      ...ENDED,
      reconnect_request: { by: "lena.brandt", at: new Date().toISOString() },
    };
    serve({ status: { user: "aisha.karim", role: "editor" }, connections: [AS_EDITOR(asked)] });
    at(PAGE);
    const { unmount } = renderApp(<IntegrationsPage />, EDITOR);
    expect(await screen.findByText(/Lena Brandt asked at/)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Ask an admin to reconnect" }),
    ).not.toBeInTheDocument();
    unmount();
    serve({ connections: [asked] });
    reconnectNeeded();
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText(/Lena Brandt asked for a reconnect at/)).toBeInTheDocument();
  });

  it("says when the request couldn't be sent", async () => {
    serve({ status: { user: "aisha.karim", role: "editor" }, connections: [AS_EDITOR(ENDED)] });
    server.use(
      http.post("/api/projects/:pid/connections/:id/reconnect-request", () =>
        HttpResponse.json({ detail: "It doesn't need reconnecting." }, { status: 409 }),
      ),
    );
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />, EDITOR);
    await user.click(await screen.findByRole("button", { name: "Ask an admin to reconnect" }));
    expect(await screen.findByText(/The request wasn't sent/)).toBeInTheDocument();
    expect(screen.queryByText(/You asked/)).not.toBeInTheDocument();
  });

  it("names the admins, with no button, when the vendor stopped answering", async () => {
    serve({ status: VIEWER, connections: [AS_EDITOR(FAILED)] });
    let posted = 0;
    server.events.on("request:start", ({ request }) => {
      if (request.method === "POST") posted += 1;
    });
    at(PAGE);
    renderApp(<IntegrationsPage />, VIEWER);
    expect(await screen.findByText("INCEPTIQ can't read GitHub")).toBeInTheDocument();
    expect(
      await screen.findByText("Only an admin can reconnect it: Sofia Lindqvist."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /reconnect/i })).not.toBeInTheDocument();
    expect(posted).toBe(0);
    server.events.removeAllListeners();
  });

  it("confirms Disconnect in place, and Cancel puts it back", async () => {
    let deleted = false;
    server.use(
      http.delete("/api/projects/:pid/connections/:id", () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Disconnect" }));
    expect(
      screen.getByRole("heading", { name: "Disconnect GitHub from Commission FY27?" }),
    ).toHaveFocus();
    expect(screen.getByText(/new requests can't read these 2 repos/)).toBeInTheDocument();
    expect(screen.getByText(/remove INCEPTIQ under your GitHub settings/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Disconnect" }));
    await user.click(screen.getByRole("button", { name: "Disconnect GitHub" }));
    await waitFor(() => {
      expect(nav.push).toHaveBeenCalledWith("/integrations/");
    });
    expect(deleted).toBe(true);
  });

  it("says when Disconnect fails, and nothing changed", async () => {
    server.use(
      http.delete("/api/projects/:pid/connections/:id", () =>
        HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 }),
      ),
    );
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Disconnect" }));
    await user.click(screen.getByRole("button", { name: "Disconnect GitHub" }));
    expect(await screen.findByText("GitHub wasn't disconnected")).toBeInTheDocument();
  });

  it("shows the stored check when the re-check fails", async () => {
    server.use(
      http.post("/api/projects/:pid/connections/:id/refresh", () =>
        HttpResponse.json({ detail: "GitHub timed out." }, { status: 502 }),
      ),
    );
    at(PAGE);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("Couldn't re-check on GitHub just now")).toBeInTheDocument();
    expect(screen.queryByText(/tries again/)).not.toBeInTheDocument();
    serve({}); // GitHub answers again
    await user.click(screen.getByRole("button", { name: "Check again" }));
    await waitFor(() => {
      expect(screen.queryByText("Couldn't re-check on GitHub just now")).not.toBeInTheDocument();
    });
    expect(screen.getByRole("heading", { name: "GitHub Healthy", level: 1 })).toHaveFocus();
  });

  it("says when a used repo is no longer granted", async () => {
    serve({ connections: [{ ...CONNECTION, missing: ["kestrel-co/gone"] }] });
    at(PAGE);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByText("The sign-in can no longer read kestrel-co/gone"),
    ).toBeInTheDocument();
    expect(screen.getByText("Not granted")).toBeInTheDocument();
  });

  it("is empty until the project uses something", async () => {
    serve({ connections: [{ ...CONNECTION, scope: { all: false, resources: [] } }] });
    at(PAGE);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByText("Commission FY27 doesn't use any of these repos yet"),
    ).toBeInTheDocument();
  });

  it("says when it isn't there any more", async () => {
    at("/integrations/?connection=con_gone");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("This connection isn't here any more")).toBeInTheDocument();
  });

  it("says when it doesn't load", async () => {
    server.use(
      http.get("/api/projects/:pid/connections", () =>
        HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 }),
      ),
    );
    at(PAGE);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("The connection didn't load")).toBeInTheDocument();
  });

  it("opens the project's GitHub page after access changed on GitHub", async () => {
    at("/integrations/?connect=github&updated=1");
    renderApp(<IntegrationsPage />);
    await waitFor(() => {
      expect(nav.replace).toHaveBeenCalledWith("/integrations/?connection=con_github&updated=1");
    });
  });
});
