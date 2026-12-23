import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AS_EDITOR, INTEGRATIONS } from "@/test/fixtures";
import { serve, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import {
  AZ_FRESH,
  AZ_INTEGRATION,
  AZ_ON,
  AZ_REFUSED,
  AZ_SIGN_IN_FAILED,
  AZ_UNANSWERED,
} from "@/test/token-fixtures";
import { IntegrationsPage } from "./IntegrationsPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.push.mockReset();
  nav.replace.mockReset();
});

const integrations = [...INTEGRATIONS, AZ_INTEGRATION];
const CREDENTIALS = "/api/projects/:pid/connections/azure_devops/credentials";
const SIGNIN = "/integrations/?connect=azure_devops&step=signin";
const refuse = (body: object) =>
  http.post(CREDENTIALS, () =>
    HttpResponse.json(
      { type: "credentials_refused", privileges: [], errors: [], detail: "x", ...body },
      { status: 422 },
    ),
  );

async function fill(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Organization"), "kestrel-co");
  await user.type(screen.getByLabelText("Personal access token"), "pat-s3cret");
  await user.click(screen.getByRole("button", { name: "Save and test" }));
}

describe("Connect Azure DevOps with a personal access token", () => {
  it("keeps Microsoft sign-in the primary, and the link swaps in the token form", async () => {
    serve({ connections: [], integrations });
    at(SIGNIN);
    renderApp(<IntegrationsPage />);
    await screen.findByRole("heading", { name: "Sign in with Microsoft" });
    expect(screen.getByRole("button", { name: /Sign in with Microsoft/ })).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Use a personal access token instead" });
    expect(link).toHaveAttribute("href", `${SIGNIN}&with=token`);
    // The router follows the link (the test's router doesn't).
    at(link.getAttribute("href") ?? "");
    expect(
      await screen.findByRole("heading", { name: "Connect with a personal access token" }),
    ).toHaveFocus();
    expect(screen.getByLabelText("Personal access token")).toHaveAttribute("type", "password");
    expect(screen.getByRole("link", { name: "Back to Microsoft sign-in" })).toHaveAttribute(
      "href",
      SIGNIN,
    );
  });

  it("opens on the token form where the deployment has no app for the sign-in", async () => {
    serve({
      connections: [],
      integrations: [...INTEGRATIONS, { ...AZ_INTEGRATION, sign_in: false }],
    });
    at(SIGNIN);
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "Connect with a personal access token" }),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: /Sign in with Microsoft/ })).toBeNull();
    expect(screen.queryByRole("link", { name: "Back to Microsoft sign-in" })).toBeNull();
    expect(screen.getByRole("link", { name: "Cancel" })).toHaveAttribute("href", "/integrations/");
  });

  it("hides the link where the manifest takes no token", async () => {
    const manifest = { ...AZ_INTEGRATION.manifest, fallback_auth: null };
    serve({
      connections: [],
      integrations: [...INTEGRATIONS, { manifest, enabled: true, sign_in: true }],
    });
    at(SIGNIN);
    renderApp(<IntegrationsPage />);
    await screen.findByRole("heading", { name: "Sign in with Microsoft" });
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: /personal access token/ })).toBeNull();
    });
  });

  it.each([
    [
      "auth_refused",
      {},
      "Azure DevOps refused this token. Check it's for this organization, has Code (Read) and hasn't expired.",
    ],
    ["unreachable", {}, "Azure DevOps didn't answer. Try again."],
  ])("words %s in a banner that takes focus, keeping both fields", async (reason, extra, words) => {
    serve({ connections: [], integrations });
    server.use(refuse({ reason, ...extra }));
    at(`${SIGNIN}&with=token`);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await screen.findByLabelText("Organization");
    await fill(user);
    const banner = await screen.findByRole("alert");
    expect(banner).toHaveTextContent(words);
    await waitFor(() => {
      expect(banner).toHaveFocus();
    });
    expect(screen.getByLabelText("Organization")).toHaveValue("kestrel-co");
    expect(screen.getByLabelText("Personal access token")).toHaveValue("pat-s3cret");
  });

  it("puts an unknown organization under its field", async () => {
    serve({ connections: [], integrations });
    server.use(refuse({ reason: "invalid_field", errors: [{ field: "organization" }] }));
    at(`${SIGNIN}&with=token`);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await screen.findByLabelText("Organization");
    await fill(user);
    expect(await screen.findByText("No organization by that name.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByLabelText("Organization")).toHaveFocus();
    });
  });

  it("saves to the scope step, sending the organization and the token", async () => {
    let sent: FormData | null = null;
    serve({ connections: [], integrations });
    server.use(
      http.post(CREDENTIALS, async ({ request }) => {
        sent = await request.formData();
        return HttpResponse.json(AZ_FRESH);
      }),
    );
    at(`${SIGNIN}&with=token`);
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await screen.findByLabelText("Organization");
    await fill(user);
    await waitFor(() => {
      expect(nav.push).toHaveBeenCalledWith("/integrations/?connect=azure_devops&step=scope");
    });
    const form = sent as FormData | null;
    expect(form?.get("config")).toBe(JSON.stringify({ organization: "kestrel-co" }));
    expect(form?.get("secrets")).toBe(JSON.stringify({ pat: "pat-s3cret" }));
  });

  it("offers the token on the failure step", async () => {
    serve({ connections: [], integrations });
    at("/integrations/?connect=azure_devops&project=prj_comp&error=unverified");
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByText(/If your organization needs an administrator to approve INCEPTIQ,/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "use a personal access token instead" }),
    ).toHaveAttribute("href", `${SIGNIN}&with=token`);
  });
});

describe("A connection made with a token", () => {
  it("says so, with both ways on and the refused-token banner for admins", async () => {
    serve({ connections: [AZ_REFUSED], integrations });
    at("/integrations/?connection=con_az");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText(/Connected with a personal access token/)).toBeInTheDocument();
    expect(await screen.findByText(/set by Sofia Lindqvist,/)).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Azure DevOps refused the tokenIt may have expired or been revoked. Paste a new one.",
    );
    expect(
      screen.getByRole("button", { name: "Sign in with Microsoft instead" }),
    ).toBeInTheDocument();
    const paste = screen.getAllByRole("button", { name: "Paste a new token" });
    expect(paste).toHaveLength(2);
    await user.click(paste[0] as HTMLElement);
    expect(await screen.findByRole("heading", { name: "Paste a new token" })).toHaveFocus();
    expect(screen.queryByLabelText("Organization")).toBeNull();
    expect(screen.getByText("kestrel-co", { selector: "code" })).toBeInTheDocument();
  });

  it("offers no sign-in where the deployment has no app for it", async () => {
    serve({
      connections: [AZ_REFUSED],
      integrations: [...INTEGRATIONS, { ...AZ_INTEGRATION, sign_in: false }],
    });
    at("/integrations/?connection=con_az");
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText(/Connected with a personal access token/)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Sign in with Microsoft instead" })).toBeNull();
    });
    expect(screen.queryByText(/which refreshes by itself/)).toBeNull();
  });

  it("tells everyone else to ask an admin", async () => {
    serve({
      status: { user: "aisha.karim", role: "editor" },
      connections: [AS_EDITOR(AZ_REFUSED)],
      integrations,
    });
    at("/integrations/?connection=con_az");
    renderApp(<IntegrationsPage />, { role: "editor", user: "aisha.karim" });
    expect(
      await screen.findByText(
        "The token was refused or Azure DevOps didn't answer. Ask an admin to paste a new token.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Paste a new token" })).toBeNull();
  });

  it("reads the same for everyone else: the token, and who connected it", async () => {
    serve({
      status: { user: "aisha.karim", role: "editor" },
      connections: [AS_EDITOR(AZ_ON)],
      integrations,
    });
    at("/integrations/?connection=con_az");
    renderApp(<IntegrationsPage />, { role: "editor", user: "aisha.karim" });
    expect(
      await screen.findByText(
        /Connected with a personal access token · connected by Sofia Lindqvist,/,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Personal access token")).toBeInTheDocument();
    expect(screen.queryByText("Refreshes automatically")).toBeNull();
  });

  it("offers Check again, not a reconnect, when Azure DevOps didn't answer the token", async () => {
    serve({ connections: [AZ_UNANSWERED], integrations });
    at("/integrations/?connection=con_az");
    renderApp(<IntegrationsPage />);
    const banner = await screen.findByRole("alert");
    expect(banner).toHaveTextContent("Azure DevOps didn't answer");
    expect(screen.getByRole("button", { name: "Check again" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Reconnect/ })).toBeNull();
  });
});

describe("A connection made with Microsoft sign-in", () => {
  it("gets the reconnect banner when it fails, never the token's", async () => {
    serve({ connections: [AZ_SIGN_IN_FAILED], integrations });
    at("/integrations/?connection=con_az");
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("button", { name: "Reconnect Azure DevOps" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("INCEPTIQ can't read Azure DevOps");
    expect(screen.queryByText(/refused the token/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Paste a new token" })).toBeNull();
  });
});
