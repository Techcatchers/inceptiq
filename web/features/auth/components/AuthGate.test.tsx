import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AuthGate } from "./AuthGate";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function respond(routes: Record<string, () => Response>) {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string) => {
      const route = routes[input];
      return Promise.resolve(route ? route() : json({ detail: "not found" }, 404));
    }),
  );
}

afterEach(() => {
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

describe("AuthGate", () => {
  it("renders the app when auth is disabled", async () => {
    respond({ "/api/auth/status": () => json({ enabled: false }) });
    render(<AuthGate>app</AuthGate>);
    expect(await screen.findByText("app")).toBeInTheDocument();
  });

  it("signs in through the built-in form", async () => {
    let signedIn = false;
    respond({
      "/api/auth/status": () =>
        json(
          signedIn
            ? { enabled: true, authenticated: true, user: "priya", role: "editor" }
            : { enabled: true, mode: "builtin" },
        ),
      "/api/auth/login": () => {
        signedIn = true;
        return json({ token: "t1" });
      },
    });
    render(<AuthGate>app</AuthGate>);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Username"), "priya");
    await user.type(screen.getByLabelText("Password"), "secret");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("app")).toBeInTheDocument();
    expect(window.localStorage.getItem("iq_auth_token")).toBe("t1");
  });

  it("shows the backend's message when sign-in fails", async () => {
    respond({
      "/api/auth/status": () => json({ enabled: true, mode: "builtin" }),
      "/api/auth/login": () => json({ detail: "Invalid credentials" }, 401),
    });
    render(<AuthGate>app</AuthGate>);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Username"), "priya");
    await user.type(screen.getByLabelText("Password"), "wrong");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid credentials");
  });

  it("shows 403 for a vendor session with no mapped role", async () => {
    respond({
      "/api/auth/status": () =>
        json({ enabled: true, mode: "custom", authenticated: true, user: "sam", role: null }),
    });
    render(<AuthGate>app</AuthGate>);
    expect(await screen.findByRole("heading", { name: "No access" })).toBeInTheDocument();
  });

  it("says so when the status can't be verified", async () => {
    respond({ "/api/auth/status": () => json({}, 500) });
    render(<AuthGate>app</AuthGate>);
    expect(await screen.findByRole("alert")).toHaveTextContent("Unable to verify the session.");
  });
});
