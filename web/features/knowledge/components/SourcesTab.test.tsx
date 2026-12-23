import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { serve, serveKb } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { KnowledgePage } from "./KnowledgePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const VIEWER = { role: "viewer", user: "ola.nwosu" } as const;

describe("Knowledge base: Sources", () => {
  it("shows each source's health in words, the kinds stored, and what came from requests", async () => {
    serveKb();
    at("/knowledge/");
    renderApp(<KnowledgePage />);
    const sources = await screen.findByRole("region", { name: "Sources" });
    const [github, anaplan] = within(sources).getAllByRole("listitem");
    expect(github).toHaveTextContent("GitHub · 2 repos");
    expect(within(github as HTMLElement).getByText("Healthy")).toBeInTheDocument();
    expect(github).toHaveTextContent("erpnext at 0993447 · comp-sync at b77d0e1 · read 2 days ago");
    expect(within(github as HTMLElement).getByRole("link", { name: /GitHub/ })).toHaveAttribute(
      "href",
      "/knowledge/?source=con_github",
    );
    expect(anaplan).toHaveTextContent("1 needs attention");
    expect(anaplan).toHaveTextContent(
      "Q3 Forecast: Your login can see this model but can't open it: ask its owner to add you, or pick another model.",
    );
    const stored = screen.getByRole("table", { name: "Entries by kind" });
    expect(within(stored).getByRole("link", { name: "Functions and symbols" })).toHaveAttribute(
      "href",
      "/knowledge/?tab=browse&kind=symbol",
    );
    expect(stored).toHaveTextContent("1,799 of 1,800");
    expect(within(stored).getByRole("link", { name: "1 failed" })).toHaveAttribute(
      "href",
      "/knowledge/?source=con_anaplan",
    );
    expect(within(stored).getAllByText("Not embedded").length).toBeGreaterThan(0);
    expect(screen.getByText("35,354 entries · 106,064 links")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Decisions" })).toHaveAttribute(
      "href",
      "/knowledge/?tab=decisions&proj=1",
    );
    expect(await screen.findByRole("tab", { name: /Decisions\s*54/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Contracts\s*2/ })).toBeInTheDocument();
  });

  it("says nothing is stored yet for a project with no connection", async () => {
    serveKb({ empty: true });
    at("/knowledge/");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("Nothing is stored yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open Integrations" })).toHaveAttribute(
      "href",
      "/integrations/",
    );
  });

  it("says it didn't load, with Try again", async () => {
    const world = serveKb({ failing: true });
    at("/knowledge/");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("The knowledge base didn't load")).toBeInTheDocument();
    world.failing = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("region", { name: "Sources" })).toBeInTheDocument();
  });

  it("turns the API's 403 into the For admins only card", async () => {
    serveKb({ forbidden: true });
    at("/knowledge/");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("For admins only")).toBeInTheDocument();
    expect(screen.queryByText("GitHub")).not.toBeInTheDocument();
  });

  it("shows anyone but an admin the card, and asks for nothing", async () => {
    serve({ status: { user: VIEWER.user, role: "viewer" } });
    const world = serveKb();
    at("/knowledge/?tab=browse");
    renderApp(<KnowledgePage />, VIEWER);
    expect(await screen.findByText("For admins only")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Home" })).toHaveAttribute("href", "/");
    expect(world.sent).toEqual([]);
  });
});
