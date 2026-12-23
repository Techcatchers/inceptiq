import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { http, HttpResponse } from "msw";
import { serveCr, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { stored, SUGGESTIONS } from "@/test/cr-suggest-api";
import { HomePage } from "./HomePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.push.mockClear();
});

describe("Home", () => {
  it("never offers general examples on a first run; typing and Enter send and open For you", async () => {
    const world = serveCr({ stage: "none" });
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    const box = await screen.findByRole("textbox", {
      name: "Describe a change in Commission FY27",
    });
    expect(
      screen.queryByText(/Try one of these examples|General examples/),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Example:/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Attach" })).toBeDisabled();
    expect(screen.getByText("Text only for now")).toBeInTheDocument();
    await user.type(box, "Pay 8% on closed deals.{Enter}");
    await vi.waitFor(() => {
      expect(nav.push).toHaveBeenCalledWith("/requests/?cr=CR-1042&tab=foryou");
    });
    expect(world.stage).toBe("running");
  });

  it("disables the composer with no system connected, saying why, with Integrations for an admin", async () => {
    serveCr({ stage: "none" });
    server.use(http.get("/api/projects/:pid/connections", () => HttpResponse.json([])));
    at("/");
    renderApp(<HomePage />);
    const line = await screen.findByText(/Connect a system so LOGIQ has something to read\./);
    const box = screen.getByRole("textbox", { name: "Describe a change in Commission FY27" });
    expect(box).toHaveAttribute("readonly");
    expect(box).toHaveAttribute("aria-disabled", "true");
    expect(box).toHaveAccessibleDescription(
      "Connect a system so LOGIQ has something to read. Open Integrations",
    );
    expect(within(line).getByRole("link", { name: "Open Integrations" })).toHaveAttribute(
      "href",
      "/integrations/",
    );
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Mention" })).toBeDisabled();
    expect(screen.queryByText(/A department you mention/)).not.toBeInTheDocument();
    // Nothing to read, so nothing to suggest from, and no chips row repeating the link.
    expect(screen.queryByRole("region", { name: /Suggestions|No requests yet/ })).toBeNull();
    expect(screen.queryByRole("group", { name: /can read/ })).toBeNull();
  });

  it("tells anyone who can't connect to ask an admin, with no link", async () => {
    serveCr({ stage: "none" });
    server.use(http.get("/api/projects/:pid/connections", () => HttpResponse.json([])));
    at("/");
    renderApp(<HomePage />, { role: "editor" });
    expect(
      await screen.findByText("Ask an admin to connect a system, so LOGIQ has something to read."),
    ).toBeVisible();
    expect(screen.queryByRole("link", { name: "Open Integrations" })).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /Describe a change/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("keeps the composer working while the connections load", async () => {
    serveCr({ stage: "none" });
    server.use(http.get("/api/projects/:pid/connections", () => new Promise<never>(() => {})));
    at("/");
    renderApp(<HomePage />);
    const box = await screen.findByRole("textbox", { name: /Describe a change/ });
    expect(box).toBeEnabled();
    expect(box).not.toHaveAttribute("aria-disabled");
    expect(screen.queryByText(/Connect a system/)).not.toBeInTheDocument();
  });

  it("says inline that a request needs a connected system when the API refuses one", async () => {
    serveCr({ stage: "none" });
    server.use(
      http.post("/api/projects/:pid/crs", () =>
        HttpResponse.json(
          {
            detail:
              "Connect a system to this project first: LOGIQ reads a request against what it's connected to",
          },
          { status: 409 },
        ),
      ),
    );
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    const box = await screen.findByRole("textbox", { name: /Describe a change/ });
    await user.type(box, "Pay 8% on closed deals.{Enter}");
    const failed = await screen.findByText("The request wasn't created");
    expect(failed.closest("[role=alert], section, div")?.textContent).toMatch(
      /Connect a system to this project first/,
    );
    expect(box).toHaveValue("Pay 8% on closed deals.");
    expect(nav.push).not.toHaveBeenCalled();
  });

  it("lists recent requests with their stage and risk", async () => {
    serveCr({});
    at("/");
    renderApp(<HomePage />);
    expect(
      await screen.findByRole("link", { name: /Pay 8% commission on closed deals/ }),
    ).toHaveAttribute("href", "/requests/?cr=CR-1042&tab=foryou");
    expect(screen.getByText(/Waiting on answers from Compensation/)).toHaveTextContent(
      "Step 1 of 4, Understand: Waiting on answers from Compensation",
    );
    expect(screen.getByText("1 request")).toBeInTheDocument();
    expect(screen.getByText(/4 · High/)).toBeInTheDocument();
    expect(
      await screen.findByRole("group", { name: "What Commission FY27 can read" }),
    ).toHaveTextContent("GitHub");
  });

  it("draws Recent and the suggestions as one list: rows in one ruled list, on the same padding", async () => {
    serveCr({ suggestions: stored() });
    at("/");
    renderApp(<HomePage />);
    const recent = await screen.findByRole("region", { name: "Recent" });
    await screen.findByText(SUGGESTIONS[0]?.text ?? "");
    const suggested = screen.getByRole("region", { name: "Suggestions" });
    const rowsOf = (region: HTMLElement) =>
      within(within(region).getByRole("list")).getAllByRole("listitem");
    const [first] = rowsOf(recent);
    const [firstSuggested] = rowsOf(suggested);
    expect(first?.className).toContain("px-card-x");
    expect(firstSuggested?.className).toContain("px-card-x");
    // The link covers its row, so the whole row takes the hover.
    expect(within(recent).getByRole("link", { name: /Pay 8% commission/ }).className).toContain(
      "after:inset-0",
    );
  });

  it("keeps the text when a send fails, says nothing was sent, and retries with the same key", async () => {
    const world = serveCr({ stage: "none", failCreate: true });
    const keys: (string | null)[] = [];
    server.use(
      http.post("/api/projects/:pid/crs", ({ request }) => {
        keys.push(request.headers.get("Idempotency-Key"));
        return undefined; // on to the world's handler
      }),
    );
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    const box = await screen.findByRole("textbox", {
      name: "Describe a change in Commission FY27",
    });
    await user.type(box, "Pay 8% on closed deals.");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("The request wasn't created")).toBeInTheDocument();
    expect(screen.getByText(/nothing was sent to anyone/)).toBeInTheDocument();
    expect(box).toHaveValue("Pay 8% on closed deals.");
    world.failCreate = false;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await vi.waitFor(() => {
      expect(nav.push).toHaveBeenCalledWith("/requests/?cr=CR-1042&tab=foryou");
    });
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBeTruthy();
    expect(keys[1]).toBe(keys[0]);
  });
});
