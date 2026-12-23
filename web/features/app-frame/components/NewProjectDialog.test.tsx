import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serve, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { ProfilePage } from "@/features/profile/components/ProfilePage";
import { HomePage } from "@/features/requests/components/HomePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.push.mockClear();
});

/** New project, from Home's project picker. */
async function openDialog() {
  at("/");
  const user = userEvent.setup();
  const home = renderApp(<HomePage />);
  await user.click(await screen.findByRole("button", { name: "Project: Commission FY27, change" }));
  await user.click(await screen.findByRole("button", { name: "New project" }));
  const dialog = await screen.findByRole("dialog", { name: "New project" });
  return { user, dialog, home };
}

describe("NewProjectDialog", () => {
  it("asks for the name only, opening on it", async () => {
    const { dialog } = await openDialog();
    const name = within(dialog).getByRole("textbox", { name: "Name" });
    await waitFor(() => {
      expect(name).toHaveFocus();
    });
    expect(within(dialog).getAllByRole("textbox")).toHaveLength(1);
    expect(
      within(dialog).getByText(/Everyone in Kestrel Components can choose it on Home/),
    ).toBeVisible();
  });

  it("refuses an empty name and a name the org has, in any case, keeping what was typed", async () => {
    const { user, dialog } = await openDialog();
    await user.click(within(dialog).getByRole("button", { name: "Create project" }));
    expect(within(dialog).getByText("Enter a name for the project.")).toBeInTheDocument();
    const name = within(dialog).getByRole("textbox", { name: "Name" });
    await user.type(name, "  commission fy27 ");
    await user.keyboard("{Enter}");
    expect(
      within(dialog).getByText(
        "There's already a project called Commission FY27. Choose another name.",
      ),
    ).toBeInTheDocument();
    expect(name).toHaveAttribute("aria-invalid", "true");
    expect(name).toHaveAttribute("aria-errormessage", "new-project-error");
    expect(name).toHaveValue("  commission fy27 ");
  });

  it("refuses a name over 60 characters, trimmed, and caps what can be typed", async () => {
    const { user, dialog } = await openDialog();
    const name = within(dialog).getByRole("textbox", { name: "Name" });
    expect(name).toHaveAttribute("maxLength", "60");
    // A paste can still land more than the cap; the browser's limit isn't the only check.
    fireEvent.change(name, { target: { value: `  ${"x".repeat(61)}  ` } });
    await user.click(within(dialog).getByRole("button", { name: "Create project" }));
    expect(within(dialog).getByText("Use at most 60 characters.")).toBeInTheDocument();
    expect(name).toHaveAttribute("aria-invalid", "true");
    fireEvent.change(name, { target: { value: `  ${"x".repeat(60)}  ` } });
    expect(within(dialog).queryByText("Use at most 60 characters.")).not.toBeInTheDocument();
  });

  it("shows the server's 409 the same way", async () => {
    server.use(
      http.post("/api/projects", () =>
        HttpResponse.json({ detail: "There's already a project called X" }, { status: 409 }),
      ),
    );
    const { user, dialog } = await openDialog();
    await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "Comp plan FY28");
    await user.click(within(dialog).getByRole("button", { name: "Create project" }));
    expect(
      await within(dialog).findByText(
        "There's already a project called Comp plan FY28. Choose another name.",
      ),
    ).toBeInTheDocument();
  });

  it("gives another 409 its own reason, never a name that isn't taken", async () => {
    // A fresh install with no business profile: `POST /api/projects` is a 409 with this reason, and
    // the web used to report it as a clash with a project that doesn't exist.
    server.use(
      http.post("/api/projects", () =>
        HttpResponse.json({ detail: "create the org first" }, { status: 409 }),
      ),
    );
    const { user, dialog } = await openDialog();
    await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "Comp plan FY28");
    await user.click(within(dialog).getByRole("button", { name: "Create project" }));
    expect(await within(dialog).findByText("Create the org first.")).toBeInTheDocument();
    expect(within(dialog).queryByText(/already a project called/)).not.toBeInTheDocument();
  });

  it("creates it by name, switches to it and says so on the Business profile", async () => {
    let sent: unknown = null;
    const made = { id: "prj_new", slug: "comp-plan-fy28", name: "Comp plan FY28" };
    const listed = [{ id: "prj_comp", slug: "comp-fy27", name: "Commission FY27" }];
    server.use(
      // The refetch after Create is slow: until it lands, the cached list must hold the new project,
      // or the tab's choice of it reads as gone and the only other project is written back.
      http.get("/api/projects", async () => {
        if (listed.length > 1) await delay(300);
        return HttpResponse.json(listed);
      }),
      http.post("/api/projects", async ({ request }) => {
        sent = await request.json();
        listed.push(made);
        return HttpResponse.json(made, { status: 201 });
      }),
    );
    const { user, dialog, home } = await openDialog();
    await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "Comp plan FY28");
    await user.click(within(dialog).getByRole("button", { name: "Create project" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(sent).toEqual({ name: "Comp plan FY28" });
    const stored = { login: "sofia.lindqvist", slug: "comp-plan-fy28", name: "Comp plan FY28" };
    expect(JSON.parse(window.sessionStorage.getItem("iq_project") ?? "null")).toEqual(stored);
    expect(window.localStorage.getItem("iq_project:sofia.lindqvist")).toBe(JSON.stringify(stored));
    expect(nav.push).toHaveBeenCalledWith("/settings/profile/");
    // Where the push lands: Home is gone; the profile focuses Add a person and says what happened.
    home.unmount();
    renderApp(<ProfilePage />);
    expect(await screen.findByRole("heading", { name: "People in Comp plan FY28" })).toBeVisible();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Add a person" })).toHaveFocus();
    });
    expect(
      await screen.findByText("Created Comp plan FY28 and switched to it. Add its people here."),
    ).toHaveAttribute("role", "status");
  });

  it("says when the create failed, and Cancel closes it", async () => {
    serve({});
    server.use(
      http.post("/api/projects", () =>
        HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 }),
      ),
    );
    const { user, dialog } = await openDialog();
    await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "Comp plan FY28");
    await user.click(within(dialog).getByRole("button", { name: "Create project" }));
    expect(await within(dialog).findByText("The project wasn't created")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("isn't offered to editors", async () => {
    serve({
      status: { user: "lena.brandt", role: "editor" },
      projects: [
        { id: "prj_comp", slug: "comp-fy27", name: "Commission FY27" },
        { id: "prj_snop", slug: "snop-2027", name: "S&OP 2027" },
      ],
    });
    window.sessionStorage.setItem(
      "iq_project",
      JSON.stringify({ login: "lena.brandt", slug: "comp-fy27", name: "Commission FY27" }),
    );
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />, { role: "editor", user: "lena.brandt" });
    await user.click(
      await screen.findByRole("button", { name: "Project: Commission FY27, change" }),
    );
    await screen.findByRole("dialog", { name: "Choose a project" });
    expect(screen.queryByRole("button", { name: "New project" })).not.toBeInTheDocument();
  });
});
