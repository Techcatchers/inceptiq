// The archived banner says where the request went: Archived in its own
// project, and, when the tab's current project is another one, a link that chooses the request's
// project (the person's click, as Home's picker does) and opens Requests on Archived.
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { crReply } from "@/test/cr-api";
import { serveCr, server } from "@/test/msw";
import { renderApp } from "@/test/render";
import type { Cr } from "../schemas";
import { ArchivedBanner } from "./ArchivedBanner";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const SOFIA = { id: "per_sofia.lindqvist", display_name: "Sofia Lindqvist" };
const ARCHIVED = { by: SOFIA, at: "2026-11-13T11:20:00Z" };
const COMP = { id: "prj_comp", slug: "comp-fy27", name: "Commission FY27" };
const OTHER = { id: "prj_new", slug: "new-project", name: "New project" };

function show(current: typeof COMP) {
  const world = serveCr({ archived: ARCHIVED });
  server.use(http.get("/api/projects", () => HttpResponse.json([COMP, OTHER])));
  window.sessionStorage.setItem(
    "iq_project",
    JSON.stringify({ login: world.user, slug: current.slug, name: current.name }),
  );
  const cr = crReply(world, { method: "GET", path: "/api/crs/CR-1042", body: null })?.body as Cr;
  renderApp(<ArchivedBanner cr={cr} archived={ARCHIVED} />, { user: world.user });
}

describe("ArchivedBanner", () => {
  it("names the request's project, with no link while that's the current one", async () => {
    show(COMP);
    expect(await screen.findByText(/Moved to Archived in Commission FY27\./)).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("links to the request's project's Archived from another project, choosing it on the click", async () => {
    const user = userEvent.setup();
    show(OTHER);
    const link = await screen.findByRole("link", { name: "Open Commission FY27's Archived" });
    expect(link).toHaveAttribute("href", "/requests/?list=archived");
    await user.click(link);
    expect(JSON.parse(window.sessionStorage.getItem("iq_project") ?? "{}")).toMatchObject({
      slug: COMP.slug,
      name: COMP.name,
    });
  });
});
