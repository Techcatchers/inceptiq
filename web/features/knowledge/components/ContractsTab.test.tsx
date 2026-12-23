import { screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { serveKb } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { KnowledgePage } from "./KnowledgePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

describe("Knowledge base: Contracts", () => {
  it("groups the versions Signed and Superseded, each opening its view", async () => {
    serveKb();
    at("/knowledge/?tab=contracts");
    renderApp(<KnowledgePage />);
    const signed = await screen.findByRole("group", { name: "Signed, 1" });
    expect(within(signed).getByRole("link", { name: "CR-1042 · contract v2" })).toHaveAttribute(
      "href",
      "/knowledge/?contract=CR-1042%3A2",
    );
    expect(signed).toHaveTextContent("5 decisions · 12 scenarios · 2 systems");
    expect(screen.getByRole("group", { name: "Superseded, 1" })).toBeInTheDocument();
    expect(screen.getByText("1 signed · 1 superseded version")).toBeInTheDocument();
  });

  it("shows a version's cover, and links to the real Contract page", async () => {
    serveKb();
    at("/knowledge/?contract=CR-1042:2");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("What it covers")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open contract v2" })).toHaveAttribute(
      "href",
      "/requests/contract/?cr=CR-1042&tab=overview",
    );
    expect(screen.getByText("· Change target · 2 entries", { exact: false })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "v1" })).toBeInTheDocument();
  });

  it("says a version that doesn't exist", async () => {
    serveKb();
    at("/knowledge/?contract=CR-1042:9");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("This contract version doesn't exist")).toBeInTheDocument();
  });
});
