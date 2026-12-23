// Home's composer mentions (ADR 0010 §4, ADR 0014), the reply box's components on the mocked API: the
// Mention picker and its footer, typing @, the chips and their removal, the cap of 3, what a send
// carries (`auto_route_departments`, `auto_route_people`) and a refused send's inline failure.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serve, server, serveCr } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { HomePage } from "./HomePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.push.mockClear();
});

const BOX = "Describe a change in Commission FY27";
const PICKER = "Mention a department or person";
const sentTo = (sent: { path: string; body: unknown }[] | undefined, end: string) =>
  (sent ?? []).filter((s) => s.path.endsWith(end)).map((s) => s.body);

async function home() {
  const user = userEvent.setup();
  renderApp(<HomePage />);
  const box = await screen.findByRole("textbox", { name: BOX });
  const mention = async (name: RegExp) => {
    await user.click(screen.getByRole("button", { name: "Mention" }));
    const picker = await screen.findByRole("dialog", { name: PICKER });
    await user.click(within(picker).getByRole("option", { name }));
    await vi.waitFor(() => {
      expect(box).toHaveFocus();
    });
  };
  return { user, box, mention };
}

describe("Home's composer mentions", () => {
  it("lists the project's people and departments, and sends a department and a person", async () => {
    const world = serveCr({ stage: "none" });
    at("/");
    const { user, box, mention } = await home();
    expect(
      screen.getByText(
        "A department you mention gets its rule questions straight away; a person you mention gets their department's rule questions and signs the request. Typing @ opens the list.",
      ),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Mention" }));
    const picker = await screen.findByRole("dialog", { name: PICKER });
    const [people, departments] = within(picker).getAllByRole("group");
    expect(people).toHaveAccessibleName("People in Commission FY27");
    expect(departments).toHaveAccessibleName("Departments");
    // Not the requester herself.
    expect(within(picker).queryByRole("option", { name: /Sofia Lindqvist/ })).toBeNull();
    expect(within(picker).getByRole("option", { name: /^Compensation/ })).toHaveTextContent(
      "Lena Brandt signs off",
    );
    expect(
      within(picker).getByText(
        "Up to 3 in one request · 0 chosen. A person you mention signs this request themselves.",
      ),
    ).toBeVisible();
    await user.click(within(picker).getByRole("option", { name: /^Compensation/ }));
    expect(await screen.findByRole("button", { name: "Remove Compensation" })).toBeInTheDocument();
    expect(screen.getByText("Mentioned Compensation.")).toBeInTheDocument();
    await vi.waitFor(() => {
      expect(box).toHaveFocus();
    });
    await mention(/Aisha Karim/);
    expect(screen.getByText("2 of 3 mentioned")).toBeInTheDocument();
    await user.type(box, "Pay 8%.{Enter}");
    await vi.waitFor(() => {
      expect(sentTo(world.sent, "/crs")).toEqual([
        {
          text: "Pay 8%.",
          auto_route_departments: ["dep_compensation"],
          auto_route_people: ["per_aisha.karim"],
        },
      ]);
    });
  });

  it("opens the list on typing @, filtered by what follows; a pick drops that @", async () => {
    const world = serveCr({ stage: "none" });
    at("/");
    const { user, box } = await home();
    await user.type(box, "Ask @");
    const picker = await screen.findByRole("dialog", { name: PICKER });
    await user.keyboard("le");
    expect(within(picker).getByRole("option", { name: /Lena Brandt/ })).toBeVisible();
    expect(within(picker).queryByRole("option", { name: /Aisha Karim/ })).toBeNull();
    await user.click(within(picker).getByRole("option", { name: /Lena Brandt/ }));
    expect(await screen.findByRole("button", { name: "Remove Lena Brandt" })).toBeInTheDocument();
    await vi.waitFor(() => {
      expect(box).toHaveFocus();
    });
    expect(box).toHaveValue("Ask ");
    await user.type(box, "{Enter}");
    await vi.waitFor(() => {
      expect(sentTo(world.sent, "/crs")).toEqual([
        { text: "Ask", auto_route_departments: [], auto_route_people: ["per_lena.brandt"] },
      ]);
    });
  });

  it("stops at 3; removing a chip frees a place and returns focus to the box", async () => {
    const world = serveCr({ stage: "none" });
    at("/");
    const { user, box, mention } = await home();
    await mention(/^Compensation/);
    await mention(/Aisha Karim/);
    await mention(/Joel Mensah/);
    expect(screen.getByText("3 of 3 mentioned")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Mention" }));
    const picker = await screen.findByRole("dialog", { name: PICKER });
    expect(within(picker).getByText("3 chosen: remove one to mention another")).toBeVisible();
    expect(within(picker).getByRole("option", { name: /Lena Brandt/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Remove Aisha Karim" }));
    expect(box).toHaveFocus();
    expect(screen.getByText("Mention removed.")).toBeInTheDocument();
    expect(screen.getByText("2 of 3 mentioned")).toBeInTheDocument();
    await user.type(box, "Pay 8%.{Enter}");
    await vi.waitFor(() => {
      expect(sentTo(world.sent, "/crs")).toEqual([
        {
          text: "Pay 8%.",
          auto_route_departments: ["dep_compensation"],
          auto_route_people: ["per_joel.mensah"],
        },
      ]);
    });
  });

  it("keeps a typed @ when the list closes with nothing picked", async () => {
    serveCr({ stage: "none" });
    at("/");
    const { user, box } = await home();
    await user.type(box, "Email @");
    await screen.findByRole("dialog", { name: PICKER });
    await user.keyboard("{Escape}");
    expect(box).toHaveValue("Email @");
  });

  it("clears the mentions when another project is chosen, keeping the text", async () => {
    serve({
      projects: [
        { id: "prj_comp", slug: "comp-fy27", name: "Commission FY27" },
        { id: "prj_snop", slug: "snop-2027", name: "S&OP 2027" },
      ],
    });
    window.sessionStorage.setItem(
      "iq_project",
      JSON.stringify({ login: "sofia.lindqvist", slug: "comp-fy27", name: "Commission FY27" }),
    );
    at("/");
    const { user, box, mention } = await home();
    await mention(/Lena Brandt/);
    await user.type(box, "Pay 8%.");
    await user.click(screen.getByRole("button", { name: "Project: Commission FY27, change" }));
    const projects = await screen.findByRole("dialog", { name: "Choose a project" });
    await user.click(within(projects).getByRole("option", { name: "S&OP 2027" }));
    const moved = await screen.findByRole("textbox", { name: "Describe a change in S&OP 2027" });
    expect(moved).toHaveValue("Pay 8%.");
    expect(screen.queryByRole("button", { name: "Remove Lena Brandt" })).toBeNull();
    expect(screen.queryByText(/of 3 mentioned/)).toBeNull();
  });

  it("shows a refused send inline, keeping the text and the mentions", async () => {
    serveCr({ stage: "none" });
    server.use(
      http.post("/api/projects/:pid/crs", () =>
        HttpResponse.json(
          { detail: "mention at most 3 departments and people in all" },
          { status: 422 },
        ),
      ),
    );
    at("/");
    const { user, box, mention } = await home();
    await mention(/Lena Brandt/);
    await user.type(box, "Pay 8%.{Enter}");
    expect(await screen.findByText("The request wasn't created")).toBeInTheDocument();
    expect(screen.getByText(/mention at most 3 departments and people in all/)).toBeVisible();
    expect(screen.getByText(/Your text and mentions are kept/)).toBeVisible();
    expect(box).toHaveValue("Pay 8%.");
    expect(screen.getByRole("button", { name: "Remove Lena Brandt" })).toBeInTheDocument();
    expect(nav.push).not.toHaveBeenCalled();
  });
});
