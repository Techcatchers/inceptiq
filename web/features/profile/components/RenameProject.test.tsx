// Rename project in place, on the People card's header (admins only): Save, Enter, Esc, Cancel, the
// shared name checks, the 409 inline, and the stored choice taking the new name.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serve, server } from "@/test/msw";
import { renderApp } from "@/test/render";
import { PeopleCard } from "./PeopleCard";
import { ProfilePage } from "./ProfilePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const TAB = "iq_project";
const LAST = "iq_project:sofia.lindqvist";
const choice = (slug: string, name: string) =>
  JSON.stringify({ login: "sofia.lindqvist", slug, name });

/** The PATCHes the page sends. */
function patches() {
  const sent: string[] = [];
  server.events.on("request:start", ({ request }) => {
    if (request.method === "PATCH") sent.push(new URL(request.url).pathname);
  });
  return sent;
}

async function openRename() {
  const user = userEvent.setup();
  renderApp(<ProfilePage />);
  const rename = await screen.findByRole("button", { name: "Rename Commission FY27" });
  await user.click(rename);
  const field = await screen.findByRole("textbox", { name: "Project name" });
  return { user, rename, field };
}

afterEach(() => {
  server.events.removeAllListeners();
  window.sessionStorage.clear();
  window.localStorage.clear();
});

describe("Rename project", () => {
  it("is offered to admins only", async () => {
    renderApp(<PeopleCard me="tomas.ferreira" />, { role: "editor", user: "tomas.ferreira" });
    expect(await screen.findByRole("heading", { name: "People in Commission FY27" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Add a person" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Rename/ })).not.toBeInTheDocument();
  });

  it("opens in place on the name, focused and selected", async () => {
    const { field } = await openRename();
    expect(field).toHaveValue("Commission FY27");
    await waitFor(() => {
      expect(field).toHaveFocus();
    });
    const input = field as HTMLInputElement;
    expect([input.selectionStart, input.selectionEnd]).toEqual([0, "Commission FY27".length]);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /People in/ })).not.toBeInTheDocument();
  });

  it("saves on Enter: the list, the tab's choice and the last choice take the name; it says so", async () => {
    window.sessionStorage.setItem(TAB, choice("comp-fy27", "Commission FY27"));
    window.localStorage.setItem(LAST, choice("comp-fy27", "Commission FY27"));
    const sent = patches();
    const { user, field } = await openRename();
    await user.clear(field);
    await user.type(field, "  Comp plan FY28 {Enter}");
    expect(await screen.findByRole("heading", { name: "People in Comp plan FY28" })).toBeVisible();
    expect(sent).toEqual(["/api/projects/prj_comp"]);
    expect(screen.getByText("Renamed to Comp plan FY28")).toHaveAttribute("role", "status");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Rename Comp plan FY28" })).toHaveFocus();
    });
    expect(window.sessionStorage.getItem(TAB)).toBe(choice("comp-fy27", "Comp plan FY28"));
    expect(window.localStorage.getItem(LAST)).toBe(choice("comp-fy27", "Comp plan FY28"));
  });

  it("leaves a stored choice of another project alone", async () => {
    window.localStorage.setItem(LAST, choice("snop-2027", "S&OP 2027"));
    window.sessionStorage.setItem(TAB, choice("comp-fy27", "Commission FY27"));
    const { user, field } = await openRename();
    await user.clear(field);
    await user.click(field);
    await user.paste("Comp plan FY28");
    const form = screen.getByRole("form", { name: "Rename Commission FY27" });
    await user.click(within(form).getByRole("button", { name: "Save" }));
    await screen.findByRole("heading", { name: "People in Comp plan FY28" });
    expect(window.localStorage.getItem(LAST)).toBe(choice("snop-2027", "S&OP 2027"));
  });

  it("cancels on Esc and on Cancel, sending nothing and giving focus back to Rename", async () => {
    const sent = patches();
    const { user, field, rename } = await openRename();
    await user.type(field, "Something else");
    await user.keyboard("{Escape}");
    expect(screen.getByRole("heading", { name: "People in Commission FY27" })).toBeVisible();
    const again = screen.getByRole("button", { name: "Rename Commission FY27" });
    await waitFor(() => {
      expect(again).toHaveFocus();
    });
    await user.click(again);
    await user.type(await screen.findByRole("textbox", { name: "Project name" }), "x");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("heading", { name: "People in Commission FY27" })).toBeVisible();
    expect(sent).toEqual([]);
    expect(rename).not.toBeInTheDocument(); // a fresh button each time it shows
  });

  it("just closes on an unchanged name, trimmed", async () => {
    const sent = patches();
    const { user, field } = await openRename();
    await user.type(field, "{End}  {Enter}");
    expect(screen.getByRole("heading", { name: "People in Commission FY27" })).toBeVisible();
    expect(screen.queryByText(/^Renamed/)).not.toBeInTheDocument();
    expect(sent).toEqual([]);
  });

  it("shows a 409 under the field, keeping the text and the focus", async () => {
    server.use(
      http.patch("/api/projects/:pid", () =>
        HttpResponse.json(
          { detail: "There's already a project called Quota FY27" },
          { status: 409 },
        ),
      ),
    );
    const { user, field } = await openRename();
    await user.clear(field);
    await user.type(field, "Quota FY27{Enter}");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      "There's already a project called Quota FY27. Choose another name.",
    );
    expect(field).toHaveValue("Quota FY27");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAttribute("aria-errormessage", "rename-project-error");
    await waitFor(() => {
      expect(field).toHaveFocus();
    });
    // Typing clears it.
    await user.type(field, "x");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("gives another 409 its own reason, never a name that isn't taken", async () => {
    server.use(
      http.patch("/api/projects/:pid", () =>
        HttpResponse.json({ detail: "create the org first" }, { status: 409 }),
      ),
    );
    const { user, field } = await openRename();
    await user.clear(field);
    await user.type(field, "Quota FY27{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Create the org first.");
    expect(screen.queryByText(/already a project called/)).not.toBeInTheDocument();
    expect(field).toHaveValue("Quota FY27");
  });

  it("refuses another listed project's name, in any case, before sending", async () => {
    const other = { id: "prj_snop", slug: "snop-2027", name: "S&OP 2027" };
    serve({ projects: [{ id: "prj_comp", slug: "comp-fy27", name: "Commission FY27" }, other] });
    window.sessionStorage.setItem(TAB, choice("comp-fy27", "Commission FY27"));
    const sent = patches();
    const { user, field } = await openRename();
    await user.clear(field);
    await user.type(field, "s&op 2027{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "There's already a project called S&OP 2027. Choose another name.",
    );
    expect(sent).toEqual([]);
  });

  it("caps the name at 60 characters and refuses an empty one", async () => {
    const { user, field } = await openRename();
    expect(field).toHaveAttribute("maxLength", "60");
    await user.clear(field);
    await user.type(field, "x".repeat(61));
    expect(field).toHaveValue("x".repeat(60));
    await user.clear(field);
    await user.type(field, "   {Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter a name for the project.");
    const card = screen.getByRole("form", { name: "Rename Commission FY27" });
    expect(within(card).getByText("Its requests, integrations and people stay with it.")).toBe(
      document.getElementById("rename-project-hint"),
    );
  });
});
