// Home's headline and its project picker, and Home's other project states.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serve, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { HomePage } from "./HomePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.replace.mockClear();
});

const COMP = { id: "prj_comp", slug: "comp-fy27", name: "Comp plan FY27" };
const SNOP = { id: "prj_snop", slug: "snop-2027", name: "S&OP 2027" };
const PARTNER = { id: "prj_partner", slug: "partner", name: "Partner commission" };
const VIEWER = { role: "viewer" as const, user: "ola.nwosu" };

function inTab(p: { slug: string; name: string }, login = "sofia.lindqvist") {
  window.sessionStorage.setItem(
    "iq_project",
    JSON.stringify({ login, slug: p.slug, name: p.name }),
  );
}

describe("ProjectHeadline", () => {
  it("names the project in the headline, and the name is the picker", async () => {
    serve({ projects: [COMP, SNOP] });
    inTab(COMP);
    at("/");
    renderApp(<HomePage />);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "What should we change in Comp plan FY27?",
      }),
    ).toBeInTheDocument();
    const trigger = screen.getByRole("button", { name: "Project: Comp plan FY27, change" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(trigger).toHaveAttribute("aria-haspopup", "dialog");
    expect(
      screen.getByRole("textbox", { name: "Describe a change in Comp plan FY27" }),
    ).toBeVisible();
    await waitFor(() => {
      expect(document.title).toBe("Comp plan FY27 · Home · INCEPTIQ");
    });
  });

  it("is plain text with one project, for anyone who can't create one", async () => {
    serve({ projects: [COMP], status: { user: VIEWER.user, role: "viewer" } });
    at("/");
    renderApp(<HomePage />, VIEWER);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "What should we change in Comp plan FY27?",
      }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Project:/ })).not.toBeInTheDocument();
  });

  it("lists every project A to Z; choosing one announces it and keeps focus on the name", async () => {
    serve({ projects: [SNOP, COMP, PARTNER] });
    inTab(COMP);
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    await user.click(
      await screen.findByRole("button", { name: "Project: Comp plan FY27, change" }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Choose a project" });
    expect(within(dialog).getByText("Projects in Kestrel Components")).toBeInTheDocument();
    expect(
      within(dialog)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Comp plan FY27", "Partner commission", "S&OP 2027"]);
    expect(within(dialog).getByRole("button", { name: "New project" })).toBeInTheDocument();
    await user.click(within(dialog).getByRole("option", { name: "S&OP 2027" }));
    const trigger = await screen.findByRole("button", { name: "Project: S&OP 2027, change" });
    await waitFor(() => {
      expect(trigger).toHaveFocus();
    });
    expect(screen.getByText("Now in S&OP 2027.")).toHaveAttribute("role", "status");
    expect(screen.getByRole("heading", { level: 1 })).toHaveAccessibleName(
      "What should we change in S&OP 2027?",
    );
  });

  it("says when nothing matches, offering New project to admins only", async () => {
    serve({ projects: [COMP, SNOP], status: { user: VIEWER.user, role: "viewer" } });
    inTab(COMP, VIEWER.user);
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />, VIEWER);
    await user.click(
      await screen.findByRole("button", { name: "Project: Comp plan FY27, change" }),
    );
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByRole("button", { name: "New project" })).not.toBeInTheDocument();
    await user.keyboard("zzz");
    expect(await within(dialog).findByText("No project matches “zzz”.")).toBeInTheDocument();
  });

  it("opens on arrival from Change on Home, and drops the parameter", async () => {
    serve({ projects: [COMP, SNOP] });
    inTab(COMP);
    at("/?choose=project");
    renderApp(<HomePage />);
    const dialog = await screen.findByRole("dialog", { name: "Choose a project" });
    await waitFor(() => {
      expect(within(dialog).getByRole("searchbox", { name: "Search projects" })).toHaveFocus();
    });
    expect(nav.replace).toHaveBeenCalledWith("/");
  });
});

describe("Home's project states", () => {
  it("asks which project first, then shows it with focus in the composer", async () => {
    serve({ projects: [SNOP, COMP] });
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Which project are you working in?" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    const list = await screen.findByRole("region", { name: "Projects in Kestrel Components" });
    expect(within(list).getByText("2 projects")).toBeInTheDocument();
    expect(within(list).queryByRole("searchbox")).not.toBeInTheDocument();
    await user.click(within(list).getByRole("button", { name: "S&OP 2027" }));
    const box = await screen.findByRole("textbox", { name: "Describe a change in S&OP 2027" });
    await waitFor(() => {
      expect(box).toHaveFocus();
    });
  });

  it("filters a long list, and names a choice that's gone", async () => {
    const many = Array.from({ length: 9 }, (_, i) => ({
      id: `prj_${String(i)}`,
      slug: `p-${String(i)}`,
      name: i === 4 ? "Revenue recognition FY27" : `Project ${String(i)}`,
    }));
    serve({ projects: many });
    window.localStorage.setItem(
      "iq_project:sofia.lindqvist",
      JSON.stringify({ slug: "gone", name: "Comp plan FY26" }),
    );
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    expect(
      await screen.findByText(
        "Comp plan FY26, the project you had last time, isn't in Kestrel Components any more.",
      ),
    ).toBeInTheDocument();
    await user.type(screen.getByRole("searchbox", { name: "Filter projects" }), "rev");
    const list = screen.getByRole("region", { name: "Projects in Kestrel Components" });
    expect(
      within(list)
        .getAllByRole("button")
        .map((b) => b.textContent),
    ).toEqual(["Revenue recognition FY27", "New project"]);
    await user.clear(screen.getByRole("searchbox", { name: "Filter projects" }));
    await user.type(screen.getByRole("searchbox", { name: "Filter projects" }), "zzz");
    expect(within(list).getByText("No project matches “zzz”.")).toBeInTheDocument();
  });

  it("asks an admin to create the first project, and tells anyone else who to ask", async () => {
    serve({ projects: [] });
    at("/");
    const { unmount } = renderApp(<HomePage />);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Create your first project" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New project" })).toBeInTheDocument();
    unmount();
    serve({ projects: [], status: { user: VIEWER.user, role: "viewer" } });
    renderApp(<HomePage />, VIEWER);
    expect(
      await screen.findByRole("heading", { level: 1, name: "There's no project yet" }),
    ).toBeInTheDocument();
    expect(await screen.findByText(/Ask Sofia Lindqvist\./)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "New project" })).not.toBeInTheDocument();
  });

  it("says when the projects didn't load, with a retry", async () => {
    server.use(
      http.get("/api/projects", () =>
        HttpResponse.json({ detail: "Database down." }, { status: 503 }),
      ),
    );
    at("/");
    renderApp(<HomePage />);
    expect(await screen.findByText("Your projects didn't load")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Home" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
