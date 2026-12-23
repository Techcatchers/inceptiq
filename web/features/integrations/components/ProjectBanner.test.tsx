import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ANAPLAN, AS_EDITOR, CONNECTION, ENDED } from "@/test/fixtures";
import { serve } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { ProjectBanner } from "./ProjectBanner";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  window.localStorage.clear();
});

describe("The project banner", () => {
  it("tells admins on every page, with Reconnect", async () => {
    serve({ connections: [ENDED] });
    at("/");
    renderApp(<ProjectBanner />);
    const region = await screen.findByRole("region", { name: "Commission FY27 alert" });
    expect(region).toHaveTextContent("GitHub needs reconnecting");
    expect(region).toHaveTextContent("can't read code until it's reconnected");
    expect(screen.getByRole("button", { name: "Reconnect GitHub" })).toBeInTheDocument();
  });

  it("lists every connection that ended in one banner", async () => {
    serve({ connections: [ENDED, { ...ANAPLAN, health: "needs_reconnect" }] });
    at("/");
    renderApp(<ProjectBanner />);
    expect(await screen.findByText("GitHub and Anaplan need reconnecting")).toBeInTheDocument();
    expect(screen.getByText(/can't read code and models until they're reconnected/)).toBeVisible();
  });

  it("tells admins who asked for the reconnect", async () => {
    const at = new Date().toISOString();
    serve({ connections: [{ ...ENDED, reconnect_request: { by: "aisha.karim", at } }] });
    renderApp(<ProjectBanner />);
    expect(await screen.findByText(/Aisha Karim asked for a reconnect at/)).toBeInTheDocument();
  });

  it("lets everyone else ask an admin", async () => {
    serve({ status: { user: "aisha.karim", role: "editor" }, connections: [AS_EDITOR(ENDED)] });
    at("/");
    const user = userEvent.setup();
    renderApp(<ProjectBanner />, { role: "editor", user: "aisha.karim" });
    await user.click(await screen.findByRole("button", { name: "Ask an admin to reconnect" }));
    expect(await screen.findByText(/You asked Sofia Lindqvist at/)).toBeInTheDocument();
  });

  it("isn't there when every connection is healthy, or on the connection's own page", async () => {
    serve({ connections: [CONNECTION] });
    at("/");
    const { unmount } = renderApp(<ProjectBanner />);
    await waitFor(() => {
      expect(screen.queryByRole("region")).not.toBeInTheDocument();
    });
    unmount();
    serve({ connections: [ENDED, { ...ANAPLAN, health: "needs_reconnect" }] });
    at("/integrations/?connection=con_github");
    renderApp(<ProjectBanner />);
    // GitHub's own page says it already: the banner keeps only the others.
    expect(await screen.findByText("Anaplan needs reconnecting")).toBeInTheDocument();
  });
});
