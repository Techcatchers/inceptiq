import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { server } from "@/test/msw";
import { renderApp } from "@/test/render";
import { ProfilePage } from "./ProfilePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  window.localStorage.clear();
});

/** Record what the people routes were sent, still answering from the shared world. */
function recordWrites() {
  const sent: { method: string; path: string; body: unknown }[] = [];
  server.events.on("request:start", ({ request }) => {
    const path = new URL(request.url).pathname;
    if (request.method === "GET" || !/business-users|departments/.test(path)) return;
    void request
      .clone()
      .json()
      .catch(() => null)
      .then((body: unknown) => sent.push({ method: request.method, path, body }));
  });
  return sent;
}

async function openAdd() {
  const user = userEvent.setup();
  renderApp(<ProfilePage />);
  const add = await screen.findByRole("button", { name: "Add a person" });
  await waitFor(() => {
    expect(add).toBeEnabled();
  });
  await user.click(add);
  const dialog = await screen.findByRole("dialog", { name: "Add a person to Commission FY27" });
  return { user, dialog };
}

async function openEdit(name: string) {
  const user = userEvent.setup();
  renderApp(<ProfilePage />);
  const people = await screen.findByRole("table");
  await user.click(within(people).getByRole("button", { name: `Edit ${name}` }));
  const dialog = await screen.findByRole("dialog", { name: `Edit ${name}` });
  return { user, dialog };
}

const row = (dialog: HTMLElement, name: string) => {
  const box = within(dialog).getByRole("checkbox", { name: new RegExp(`^${name}`) });
  const li = box.closest("li");
  if (!li) throw new Error(name);
  return { box, li };
};

afterEach(() => {
  server.events.removeAllListeners();
});

describe("PersonDialog: Add", () => {
  it("opens on the username field and lists every org department with who is in it", async () => {
    const { dialog } = await openAdd();
    const login = within(dialog).getByRole("combobox", { name: "Username or email" });
    await waitFor(() => {
      expect(login).toHaveFocus();
    });
    expect(login).toHaveAttribute("autocomplete", "off");
    expect(row(dialog, "Finance").li).toHaveTextContent("Tomás Ferreira signs off · 2 people");
    expect(row(dialog, "HR & Legal").li).toHaveTextContent("Nobody signs off · 1 person");
    expect(row(dialog, "IT").li).toHaveTextContent("Nobody in Commission FY27 yet");
  });

  it("suggests the org's people by name, and picking one fills in their login", async () => {
    const { user, dialog } = await openAdd();
    const login = within(dialog).getByRole("combobox", { name: "Username or email" });
    await user.type(login, "hel");
    const option = await screen.findByRole("option", { name: /Helen Strand/ });
    expect(option).toHaveTextContent("helen.strand");
    await user.click(option);
    expect(login).toHaveValue("helen.strand");
    await user.clear(login);
    await user.type(login, "len");
    expect(await screen.findByRole("option", { name: /Lena Brandt/ })).toHaveTextContent(
      "Already in Commission FY27",
    );
  });

  it("refuses an empty or malformed login and no department, inline", async () => {
    const { user, dialog } = await openAdd();
    await user.click(within(dialog).getByRole("button", { name: "Add person" }));
    expect(within(dialog).getByText("Enter a username or an email address.")).toBeInTheDocument();
    expect(within(dialog).getByText("Choose at least one department.")).toBeInTheDocument();
    const login = within(dialog).getByRole("combobox", { name: "Username or email" });
    await user.type(login, "priya shah");
    await user.click(within(dialog).getByRole("button", { name: "Add person" }));
    expect(
      within(dialog).getByText("That isn't a username or an email address."),
    ).toBeInTheDocument();
    expect(login).toHaveAttribute("aria-invalid", "true");
    expect(login).toHaveAttribute("aria-errormessage");
  });

  it("refuses someone already in the project, and offers to edit them instead", async () => {
    const { user, dialog } = await openAdd();
    await user.type(
      within(dialog).getByRole("combobox", { name: "Username or email" }),
      "Lena.Brandt",
    );
    await user.tab(); // leaves the field, closing its suggestions
    await user.click(row(dialog, "Finance").box);
    await user.click(within(dialog).getByRole("button", { name: "Add person" }));
    expect(within(dialog).getByText("Lena Brandt is already in Commission FY27.")).toBeVisible();
    await user.click(within(dialog).getByRole("button", { name: "Edit Lena instead" }));
    expect(await screen.findByRole("dialog", { name: "Edit Lena Brandt" })).toBeInTheDocument();
  });

  it("adds a person with two departments, one signing off, and announces it", async () => {
    const sent = recordWrites();
    const { user, dialog } = await openAdd();
    await user.type(
      within(dialog).getByRole("combobox", { name: "Username or email" }),
      "helen.strand",
    );
    await user.tab();
    await user.click(row(dialog, "IT").box);
    await user.click(row(dialog, "Finance").box);
    await user.click(within(dialog).getByRole("switch", { name: "Signs off for IT" }));
    expect(within(dialog).getByRole("switch", { name: "Signs off for IT" })).toBeChecked();
    expect(within(dialog).getByRole("switch", { name: "Signs off for Finance" })).not.toBeChecked();
    await user.click(within(dialog).getByRole("button", { name: "Add person" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(sent[0]).toMatchObject({
      method: "POST",
      body: {
        login: "helen.strand",
        departments: [
          { department_id: "dep_it", signs_off: true },
          { department_id: "dep_finance", signs_off: false },
        ],
      },
    });
    expect(await screen.findByText("Added helen.strand to Commission FY27.")).toBeInTheDocument();
    expect(await screen.findByRole("row", { name: /Helen Strand/ })).toBeInTheDocument();
  });

  it("creates a department in place and chooses it; refuses an empty or existing name", async () => {
    const { user, dialog } = await openAdd();
    await user.click(within(dialog).getByRole("button", { name: "Create department" }));
    const field = within(dialog).getByRole("textbox", { name: "New department" });
    await waitFor(() => {
      expect(field).toHaveFocus();
    });
    await user.keyboard("{Enter}");
    expect(within(dialog).getByText("Enter a name for the department.")).toBeInTheDocument();
    await user.type(field, "finance{Enter}");
    expect(within(dialog).getByText("Finance already exists.")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Choose Finance" }));
    expect(row(dialog, "Finance").box).toBeChecked();
    await user.click(within(dialog).getByRole("button", { name: "Create department" }));
    await user.type(
      within(dialog).getByRole("textbox", { name: "New department" }),
      "Revenue Operations{Enter}",
    );
    const made = await within(dialog).findByRole("checkbox", { name: /^Revenue Operations/ });
    expect(made).toBeChecked();
    await waitFor(() => {
      expect(made).toHaveFocus();
    });
    expect(made.closest("li")).toHaveTextContent("New");
    expect(
      within(dialog).getByText("Created Revenue Operations and chose it for this person."),
    ).toBeInTheDocument();
  });

  it("focuses a created department even when a frame comes before it is drawn", async () => {
    const { user, dialog } = await openAdd();
    await user.click(within(dialog).getByRole("button", { name: "Create department" }));
    await user.type(
      within(dialog).getByRole("textbox", { name: "New department" }),
      "Revenue Operations",
    );
    // A busy computer: the next frame is due before React has drawn the API's answer.
    const frame = vi.spyOn(window, "requestAnimationFrame").mockImplementation((draw) => {
      queueMicrotask(() => {
        draw(performance.now());
      });
      return 0;
    });
    await user.keyboard("{Enter}");
    const made = await within(dialog).findByRole("checkbox", { name: /^Revenue Operations/ });
    frame.mockRestore();
    await waitFor(() => {
      expect(made).toHaveFocus();
    });
  });

  it("closes the create box with Esc before the dialog", async () => {
    const { user, dialog } = await openAdd();
    await user.click(within(dialog).getByRole("button", { name: "Create department" }));
    await user.keyboard("{Escape}");
    expect(
      within(dialog).queryByRole("textbox", { name: "New department" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await waitFor(() => {
      expect(within(dialog).getByRole("button", { name: "Create department" })).toHaveFocus();
    });
  });

  it("shows any other failure as a banner, keeping what was typed", async () => {
    server.use(
      http.post("/api/projects/:pid/business-users", () =>
        HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 }),
      ),
    );
    const { user, dialog } = await openAdd();
    const login = within(dialog).getByRole("combobox", { name: "Username or email" });
    await user.type(login, "helen.strand");
    await user.tab();
    await user.click(row(dialog, "IT").box);
    await user.click(within(dialog).getByRole("button", { name: "Add person" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "The database is unavailable. Everything you entered is still here.",
    );
    expect(login).toHaveValue("helen.strand");
    expect(row(dialog, "IT").box).toBeChecked();
  });
});

describe("PersonDialog: Edit", () => {
  it("shows who, read-only, and warns when turning off a department's last sign-off", async () => {
    const sent = recordWrites();
    const { user, dialog } = await openEdit("Aisha Karim");
    expect(within(dialog).queryByRole("combobox")).not.toBeInTheDocument();
    expect(dialog).toHaveTextContent("Editor · from sign-in");
    expect(row(dialog, "Sales Operations").li).toHaveTextContent("Nobody else in Commission FY27");
    await user.click(
      within(dialog).getByRole("switch", { name: "Signs off for Sales Operations" }),
    );
    expect(row(dialog, "Sales Operations").li).toHaveTextContent(
      "Nobody else signs off for Sales Operations. Its questions will go back to the requester.",
    );
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(sent[0]).toMatchObject({
      method: "PATCH",
      path: "/api/projects/prj_comp/business-users/bu_aisha.karim",
      body: { departments: [{ department_id: "dep_sales_operations", signs_off: false }] },
    });
    expect(await screen.findByText("Saved Aisha Karim.")).toBeInTheDocument();
  });

  it("refuses saving with no department", async () => {
    const { user, dialog } = await openEdit("Joel Mensah");
    await user.click(row(dialog, "HR & Legal").box);
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    expect(within(dialog).getByText("Choose at least one department.")).toBeInTheDocument();
  });

  it("removes after confirming in place, saying who will be left signing off", async () => {
    const sent = recordWrites();
    const { user, dialog } = await openEdit("Aisha Karim");
    await user.click(within(dialog).getByRole("button", { name: "Remove from Commission FY27" }));
    const confirm = within(dialog).getByRole("group", {
      name: /Remove Aisha Karim from Commission FY27\?/,
    });
    expect(confirm).toHaveTextContent(
      "Answers and signatures already given stay on their requests. Sales Operations will have nobody who signs off, so its questions go back to the requester.",
    );
    expect(within(dialog).queryByRole("button", { name: "Close" })).not.toBeInTheDocument();
    await user.click(within(confirm).getByRole("button", { name: "Remove Aisha" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(sent[0]).toMatchObject({ method: "DELETE" });
    expect(
      await screen.findByText("Removed Aisha Karim from Commission FY27."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("row", { name: /Aisha Karim/ })).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Add a person" })).toHaveFocus();
    });
  });

  it("cancels the remove with Esc, keeping the dialog", async () => {
    const { user, dialog } = await openEdit("Tomás Ferreira");
    await user.click(within(dialog).getByRole("button", { name: "Remove from Commission FY27" }));
    expect(dialog).toHaveTextContent(
      "Finance will have nobody who signs off, so its questions go back to the requester.",
    );
    await user.keyboard("{Escape}");
    expect(screen.getByRole("dialog", { name: "Edit Tomás Ferreira" })).toBeInTheDocument();
    expect(
      within(dialog).getByRole("button", { name: "Remove from Commission FY27" }),
    ).toBeInTheDocument();
  });
});
