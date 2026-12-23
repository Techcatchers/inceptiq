import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { serve, server } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { AppFrame } from "./AppFrame";
import { RouteError } from "./RouteError";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

describe("AppFrame", () => {
  it("shows the org, the destinations, the bell and the account, and no project switcher", async () => {
    at("/integrations/");
    renderApp(<AppFrame>page</AppFrame>);
    expect(await screen.findByRole("link", { name: "Kestrel Components: Home" })).toHaveAttribute(
      "href",
      "/",
    );
    expect(
      await screen.findByRole("button", { name: "Updates in Commission FY27" }),
    ).toBeInTheDocument();
    // The project is chosen on Home only.
    expect(screen.queryByRole("button", { name: /project/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Integrations" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Home" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("main")).toHaveTextContent("page");
  });

  it("opens the bell's feed, empty until something waits for you", async () => {
    const user = userEvent.setup();
    renderApp(<AppFrame>page</AppFrame>);
    await user.click(await screen.findByRole("button", { name: "Updates in Commission FY27" }));
    expect(await screen.findByText("Nothing waiting for you")).toBeInTheDocument();
    expect(screen.getByText(/Low and Medium risk go into a daily digest/)).toBeInTheDocument();
  });

  it("gives admins the business profile in the account menu", async () => {
    const user = userEvent.setup();
    renderApp(<AppFrame>page</AppFrame>);
    await user.click(await screen.findByRole("button", { name: "Account: Sofia Lindqvist" }));
    expect(await screen.findByRole("menuitem", { name: "Business profile" })).toHaveAttribute(
      "href",
      "/settings/profile/",
    );
    expect(screen.getByRole("menuitem", { name: "Knowledge base" })).toHaveAttribute(
      "href",
      "/knowledge/",
    );
    expect(screen.getByRole("menuitem", { name: "Sign out" })).toBeInTheDocument();
  });

  it("keeps the business profile from everyone else", async () => {
    serve({ status: { user: "ola.nwosu", role: "viewer" } });
    const user = userEvent.setup();
    renderApp(<AppFrame>page</AppFrame>, { role: "viewer", user: "ola.nwosu" });
    await user.click(await screen.findByRole("button", { name: "Account: Ola Nwosu" }));
    expect(await screen.findByRole("menuitem", { name: "Sign out" })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "Business profile" })).not.toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "Knowledge base" })).not.toBeInTheDocument();
  });

  it("is the setup bar before the org exists", async () => {
    serve({ org: null, projects: [] });
    renderApp(<AppFrame>page</AppFrame>);
    expect(await screen.findByText("Setting up")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
  });

  it("says so, with a retry, when the org doesn't load, and keeps the normal bar", async () => {
    server.use(
      http.get("/api/org", () => HttpResponse.json({ detail: "Database down." }, { status: 500 })),
    );
    renderApp(<AppFrame>page</AppFrame>);
    expect(await screen.findByText("Your organisation didn't load")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.queryByText("Setting up")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "INCEPTIQ: Home" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
  });
});

describe("RouteError", () => {
  it("reports the error through lib/log and offers a retry", async () => {
    const logged: unknown[] = [];
    server.use(
      http.post("/api/client-logs", async ({ request }) => {
        logged.push(await request.json());
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const retry = vi.fn();
    const user = userEvent.setup();
    renderApp(<RouteError error={new Error("boom")} retry={retry} where="test" />);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalled();
    await waitFor(() => {
      expect(logged).toMatchObject([{ event: "ui.client_error", message: "boom", where: "test" }]);
    });
  });
});
