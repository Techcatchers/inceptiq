// A department's question for the people in it (ADR 0014 §3) on the mocked API: the sign-off person
// answers or assigns it from the anchored picker; the assignee answers it for the department; anyone
// else in it sees it read only, with who it waits on.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { CrPage } from "./CrPage";
import { InboxPage } from "./InboxPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const CR = "/requests/?cr=CR-1042";
const LENA = { user: "lena.brandt", role: "editor" as const };
const TOMAS = { user: "tomas.ferreira", role: "editor" as const };
const TOMAS_REF = { id: "per_tomas.ferreira", display_name: "Tomás Ferreira" };

describe("a sign-off person's question", () => {
  it("says it's the department's, keeps the options live, and assigns it from the picker", async () => {
    const world = serveCr({ routing: "signoff", user: LENA.user });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />, LENA);
    const strip = await screen.findByText(
      "Compensation's question. Answer it, or assign it to someone in Compensation.",
    );
    expect(screen.getByText(/you sign off for Compensation/)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /An accelerator/ })).toBeInTheDocument();
    const assign = screen.getByRole("button", { name: "Assign" });
    expect(assign).toHaveAccessibleDescription(strip.textContent);
    await user.click(assign);
    const picker = await screen.findByRole("dialog", {
      name: "Assign D4 to someone in Compensation",
    });
    expect(within(picker).getByRole("group", { name: "People in Compensation" })).toBeVisible();
    const tomas = within(picker).getByRole("option", { name: /Tomás Ferreira/ });
    expect(tomas).toHaveTextContent(/Compensation · signed in \d+ Nov/);
    expect(within(picker).queryByRole("option", { name: /Lena Brandt/ })).not.toBeInTheDocument();
    expect(within(picker).getByRole("button", { name: "Assign" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    await user.type(within(picker).getByRole("searchbox"), "tom");
    await user.keyboard("{ArrowDown}{Enter}");
    await user.click(within(picker).getByRole("button", { name: "Assign to Tomás" }));
    await vi.waitFor(() => {
      expect(world.sent?.filter((s) => s.path.endsWith("/assign")).map((s) => s.body)).toEqual([
        { person_id: "per_tomas.ferreira" },
      ]);
    });
    expect(
      await screen.findByText("Assigned D4 to Tomás Ferreira. Tomás answers it for Compensation."),
    ).toBeInTheDocument();
  });

  it("closes the picker on Esc and gives focus back to Assign", async () => {
    serveCr({ routing: "signoff", user: LENA.user });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />, LENA);
    const assign = await screen.findByRole("button", { name: "Assign" });
    await user.click(assign);
    await screen.findByRole("dialog", { name: "Assign D4 to someone in Compensation" });
    await user.keyboard("{Escape}");
    await vi.waitFor(() => {
      expect(assign).toHaveFocus();
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("someone else in the department", () => {
  it("gets a read-only department card on For you: what it's asked, and who it waits on", async () => {
    serveCr({ routing: "signoff", user: TOMAS.user });
    at(CR);
    renderApp(<CrPage />, TOMAS);
    expect(await screen.findByText("Compensation is asked D4")).toBeInTheDocument();
    // The line names the department's people, from a second query (the project's business users).
    expect(
      await screen.findByText(
        "Waiting for Lena Brandt to answer or assign it. You're told if it's assigned to you.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("What needs you, as Compensation")).toBeInTheDocument();
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Send/ })).not.toBeInTheDocument();
  });

  it("sees the question itself read only from the inbox: no radios and no footer", async () => {
    serveCr({ routing: "signoff", user: TOMAS.user });
    at("/inbox/");
    const inbox = renderApp(<InboxPage />, TOMAS);
    expect(await screen.findByText("Compensation is asked D4")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^View D4/ })).toBeInTheDocument();
    inbox.unmount();
    at("/inbox/?q=Q-1042-05");
    renderApp(<InboxPage />, TOMAS);
    expect(
      await screen.findByText(
        "Waiting for Compensation's sign-off: Lena Brandt answers it, or assigns it to someone in Compensation.",
      ),
    ).toBeInTheDocument();
    const options = screen.getByRole("region", { name: "The options LOGIQ gave Compensation" });
    expect(within(options).getAllByRole("listitem").length).toBeGreaterThan(1);
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Not mine/ })).not.toBeInTheDocument();
  });

  it("answers it for the department once it's assigned, saying who assigned it and when", async () => {
    serveCr({ routing: "signoff", user: TOMAS.user, assignee: TOMAS_REF });
    at(CR);
    renderApp(<CrPage />, TOMAS);
    expect(
      await screen.findByText(
        /^Lena Brandt assigned this to you · .*10:12\. You answer it for Compensation\.$/,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/asks you, for/)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /An accelerator/ })).toBeInTheDocument();
  });
});
