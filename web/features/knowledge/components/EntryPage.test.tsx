import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { serveKb } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { KnowledgePage } from "./KnowledgePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

describe("Knowledge base: an entry", () => {
  it("leads with its finding, its signature and where it came from, focused on the headline", async () => {
    serveKb();
    at("/knowledge/?node=13835");
    renderApp(<KnowledgePage />);
    const title = await screen.findByRole("heading", { level: 1, name: "calculate_commission" });
    expect(title).toHaveFocus();
    expect(screen.getByRole("region", { name: "Links to check" })).toHaveTextContent(
      "All 4 of its calls were matched by name only.",
    );
    expect(screen.getByRole("region", { name: "Signature" })).toHaveTextContent(
      "def calculate_commission(self)",
    );
    expect(screen.getByText("No docstring.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open L259–L291 at 0993447/ })).toHaveAttribute(
      "target",
      "_blank",
    );
    expect(screen.getByRole("link", { name: "GitHub" })).toHaveAttribute(
      "href",
      "/knowledge/?source=con_github",
    );
    expect(screen.getByRole("button", { name: "Copy the commit" })).toBeInTheDocument();
    expect(screen.getByText("symbol · 13835")).toBeInTheDocument();
  });

  it("draws the neighbourhood as links with full sentences, and lists the links by kind", async () => {
    serveKb();
    at("/knowledge/?node=13835");
    renderApp(<KnowledgePage />);
    const canvas = await screen.findByRole("group", {
      name: "Links in and out of calculate_commission",
    });
    expect(
      within(canvas).getByRole("link", { name: "SellingController contains calculate_commission" }),
    ).toHaveAttribute("href", "/knowledge/?node=201");
    expect(
      within(canvas).getByRole("link", {
        name: "flt called by calculate_commission, matched by name only",
      }),
    ).toBeInTheDocument();
    expect(within(canvas).queryByRole("link", { name: /this entry/ })).not.toBeInTheDocument();
    // The legend says it, and each name-only node does under 40rem.
    expect(screen.getAllByText("Matched by name only").length).toBeGreaterThan(1);
    const links = screen.getByRole("region", { name: "Links" });
    expect(within(links).getByRole("group", { name: "Called by, 4" })).toHaveTextContent(
      "matched by name only",
    );
    expect(screen.getByRole("region", { name: "Used in" })).toHaveTextContent(
      "CR-1042 · contract v2",
    );
  });

  it("shows a line item's formula, and its embedded text behind a disclosure", async () => {
    serveKb();
    at("/knowledge/?node=400");
    renderApp(<KnowledgePage />);
    expect(await screen.findByRole("region", { name: "Formula" })).toHaveTextContent(
      "IF Hitting Plan THEN Tier Commission ELSE 0",
    );
    await userEvent.click(screen.getByRole("button", { name: "Show the embedded text" }));
    expect(screen.getByText(/not checked against today's text/)).toBeInTheDocument();
    expect(screen.getByText("Final Variable Pay: IF Hitting Plan")).toBeInTheDocument();
  });

  it("says No links in or out for an entry with none", async () => {
    serveKb();
    at("/knowledge/?node=201");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("No links in or out.")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Links" })).not.toBeInTheDocument();
  });

  it("says an entry is gone since the last sync, with Back to Browse", async () => {
    serveKb();
    at("/knowledge/?node=999");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("This entry is gone since the last sync")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Browse" })).toHaveAttribute(
      "href",
      "/knowledge/?tab=browse",
    );
  });
});
