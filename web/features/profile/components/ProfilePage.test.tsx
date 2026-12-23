import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BUSINESS_USERS } from "@/test/fixtures";
import { serve, server } from "@/test/msw";
import { renderApp } from "@/test/render";
import { ProfilePage } from "./ProfilePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  window.localStorage.clear();
});

const table = () =>
  screen.findByRole("table", {
    name: "People in Commission FY27, with their departments, app role and sign-in",
  });

describe("ProfilePage", () => {
  it("shows the org, then the current project's people by name, as the focus card", async () => {
    renderApp(<ProfilePage />);
    expect(screen.getByRole("heading", { name: "Business profile", level: 1 })).toBeInTheDocument();
    expect(await screen.findByLabelText("Name of the organisation")).toHaveValue(
      "Kestrel Components",
    );
    expect(
      await screen.findByRole("heading", { name: "People in Commission FY27" }),
    ).toBeInTheDocument();
    expect(screen.getByText("7 people")).toBeInTheDocument();
    expect(screen.getByText("Owner: Sofia Lindqvist (sofia.lindqvist)")).toBeInTheDocument();
    const rows = within(await table()).getAllByRole("row");
    // You first, then by name.
    expect(rows[1]).toHaveTextContent(/Sofia Lindqvist.*sofia\.lindqvist · you/);
    expect(rows[2]).toHaveTextContent("Aisha Karim");
    expect(screen.queryByText("comp-fy27")).not.toBeInTheDocument();
  });

  it("shows departments with Signs off first, the app role read-only, and sign-in", async () => {
    renderApp(<ProfilePage />);
    const people = await table();
    const tomas = within(people).getByRole("row", { name: /Tomás Ferreira/ });
    expect(
      within(tomas)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["FinanceSigns off", "Compensation"]);
    expect(tomas).toHaveTextContent("Editor");
    expect(within(tomas).queryByRole("combobox")).not.toBeInTheDocument();
    const kenji = within(people).getByRole("row", { name: /kenji\.watanabe@kestrel\.example/ });
    expect(kenji).toHaveTextContent("Invited by email");
    expect(kenji).toHaveTextContent("Comes from their first sign-in");
    expect(within(kenji).getByText("—")).toHaveAttribute("aria-hidden", "true");
    expect(kenji).toHaveTextContent("Not signed in yet");
    expect(tomas).toHaveTextContent(/Signed in \d+ Nov/);
    expect(within(tomas).getByRole("button", { name: "Edit Tomás Ferreira" })).toBeInTheDocument();
  });

  it("warns once about a department whose members have nobody who signs off", async () => {
    const user = userEvent.setup();
    renderApp(<ProfilePage />);
    const notice = await screen.findByRole("region", {
      name: "Departments with nobody who signs off",
    });
    expect(within(notice).getAllByRole("listitem")).toHaveLength(1);
    expect(notice).toHaveTextContent(
      "HR & Legal has nobody who signs off, so its questions go back to the requester.",
    );
    // IT has nobody in the project, so it isn't named.
    expect(notice).not.toHaveTextContent("IT");
    await user.click(within(notice).getByRole("button", { name: "Edit Joel Mensah" }));
    expect(await screen.findByRole("dialog", { name: "Edit Joel Mensah" })).toBeInTheDocument();
  });

  it("shows no notice when every department has someone who signs off", async () => {
    serve({ businessUsers: BUSINESS_USERS.filter((u) => u.login !== "joel.mensah") });
    renderApp(<ProfilePage />);
    await table();
    expect(screen.queryByRole("region", { name: /nobody who signs off/ })).not.toBeInTheDocument();
  });

  it("loads the people on their own, with the card's header kept", async () => {
    server.use(
      http.get("/api/projects/:pid/business-users", () => new Promise<never>(() => undefined)),
    );
    renderApp(<ProfilePage />);
    const heading = await screen.findByRole("heading", { name: "People in Commission FY27" });
    expect(screen.getByText("Loading the people in Commission FY27…")).toBeInTheDocument();
    expect(heading.closest("[aria-busy]")).toHaveAttribute("aria-busy", "true");
    expect(await screen.findByLabelText("Name of the organisation")).toBeInTheDocument();
  });

  it("says when the people didn't load, with Try again", async () => {
    serve({ businessUsers: "fail" });
    renderApp(<ProfilePage />);
    expect(await screen.findByText("Commission FY27's people didn't load")).toBeInTheDocument();
    expect(screen.getByText(/The database is unavailable/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("says only you are in the project, keeping your row", async () => {
    serve({ businessUsers: BUSINESS_USERS.filter((u) => u.login === "sofia.lindqvist") });
    renderApp(<ProfilePage />);
    expect(await screen.findByText("Only you are in Commission FY27 so far.")).toBeInTheDocument();
    expect(within(await table()).getAllByRole("row")).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Add a person" })).toBeInTheDocument();
  });

  it("with no project yet, says how to make one", async () => {
    serve({ projects: [] });
    renderApp(<ProfilePage />);
    expect(
      await screen.findByText(/No project yet\. People are added per project\./),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "Add a person" })).not.toBeInTheDocument();
  });

  it("saves the organisation from its own card, and says when", async () => {
    let sent: unknown = null;
    server.use(
      http.put("/api/org", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({
          id: "o",
          slug: "kestrel-components",
          name: "Kestrel Co",
          has_logo: false,
        });
      }),
    );
    const user = userEvent.setup();
    renderApp(<ProfilePage />);
    const name = await screen.findByLabelText("Name of the organisation");
    await user.clear(name);
    await user.type(name, "Kestrel Co");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/^Saved \d\d:\d\d$/)).toBeInTheDocument();
    expect(sent).toEqual({ slug: "kestrel-components", name: "Kestrel Co" });
  });

  it("creates the org on first run, and refuses an empty name", async () => {
    serve({ org: null, projects: [] });
    let sent: unknown = null;
    server.use(
      http.put("/api/org", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ id: "o", slug: "kestrel", name: "Kestrel", has_logo: false });
      }),
    );
    const user = userEvent.setup();
    renderApp(<ProfilePage />);
    await user.click(await screen.findByRole("button", { name: "Save" }));
    expect(screen.getByText("Enter your organisation's name.")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Name of the organisation"), "Kestrel");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent).toEqual({ slug: "kestrel", name: "Kestrel" });
    });
  });

  it("keeps what was typed when the org save fails", async () => {
    serve({ orgPut: 503 });
    const user = userEvent.setup();
    renderApp(<ProfilePage />);
    const name = await screen.findByLabelText("Name of the organisation");
    await user.type(name, " Ltd");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The organisation wasn't saved: The database is unavailable.",
    );
    expect(name).toHaveValue("Kestrel Components Ltd");
  });

  it("tells editors and viewers only admins edit it, and whom to ask about the project", async () => {
    renderApp(<ProfilePage />, { role: "viewer", user: "ola.nwosu" });
    expect(screen.getByText("Only admins edit the business profile")).toBeInTheDocument();
    expect(
      await screen.findByText(
        "Questions about Commission FY27? Ask its owner, Sofia Lindqvist (sofia.lindqvist).",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("says when a project's owner wasn't recorded", async () => {
    serve({ projects: [{ id: "prj_old", slug: "old", name: "Old", owner: null }] });
    renderApp(<ProfilePage />);
    expect(await screen.findByText("Owner not recorded")).toBeInTheDocument();
  });
});
