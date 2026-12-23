// ADR 0008 §4 on the Impact tab: each repo's sync time, the decisions a file bears on, why a reading
// is stale, the author question's file with no lines, and the Data models card in each of its states.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DATA_MODELS } from "@/test/cr1042-impact-files";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const IMPACT = "/requests/?cr=CR-1042&tab=impact";
const KENJI = { user: "kenji.watanabe", role: "editor" as const };

describe("Impact's follow-ups", () => {
  it("times the exploration relatively, once, and tags each file with the decisions raised from it", async () => {
    serveCr({ impact: "done" });
    at(IMPACT);
    renderApp(<CrPage />);
    const steps = await screen.findByRole("list", { name: "Exploration, step by step" });
    // Every sync reads the same as the header's time, so no row repeats it; the exact one is on hover.
    expect(steps.querySelectorAll("time")).toHaveLength(0);
    const card = steps.parentElement;
    expect(card?.querySelector("time")).toHaveAttribute(
      "title",
      expect.stringMatching(/13 Nov 2026/),
    );
    const tags = screen
      .getAllByRole("list", { name: "Decisions raised from this file" })
      .map((list) =>
        within(list)
          .getAllByRole("listitem")
          .map((li) => li.textContent),
      );
    expect(tags).toEqual([["D1", "D3a"], ["D3a"], ["D2"]]);
  });

  it("says which repo moved on when the reading is stale", async () => {
    serveCr({ impact: "stale" });
    at(IMPACT);
    renderApp(<CrPage />);
    expect(
      await screen.findByText(/^erpnext has new commits since it was explored at a91f0c2\./),
    ).toBeInTheDocument();
    expect(screen.getByText("Stale: explored at a91f0c2; now at c03d7e1")).toBeInTheDocument();
  });

  it("lists the data models by rank, three then Show 2 more, each linking at the commit", async () => {
    serveCr({ impact: "done" });
    at(IMPACT);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByRole("heading", { name: "Data models" })).toBeInTheDocument();
    expect(screen.getByText("5 files in erpnext")).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Data models, by rank" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(3);
    const first = within(list).getByRole("link", {
      name: "erpnext/accounts/doctype/sales_invoice/sales_invoice.json at a91f0c2, opens in a new tab",
    });
    expect(first).toHaveAttribute("target", "_blank");
    expect(within(list).getAllByText("commission")).toHaveLength(3);
    await user.click(screen.getByRole("button", { name: "Show 2 more" }));
    const more = await screen.findByRole("list", { name: "More data models, by rank" });
    expect(within(more).getByText("Close in meaning to the request")).toBeInTheDocument();
  });

  it("shows paths as text without a url, and None found when the index matched nothing", async () => {
    serveCr({
      impact: "done",
      dataModels: DATA_MODELS.slice(0, 2).map((m) => ({ ...m, url: null })),
    });
    at(IMPACT);
    const { unmount } = renderApp(<CrPage />);
    const list = await screen.findByRole("list", { name: "Data models, by rank" });
    expect(within(list).queryByRole("link")).toBeNull();
    expect(screen.queryByRole("button", { name: /Show \d more/ })).toBeNull();
    unmount();

    serveCr({ impact: "done", dataModels: [] });
    renderApp(<CrPage />);
    expect(await screen.findByText("None found")).toBeInTheDocument();
    expect(
      screen.getByText("The index matched no doctype file to this request's terms."),
    ).toBeInTheDocument();
  });

  it("has no data models card without a code connection", async () => {
    serveCr({ impact: "nocode" });
    at(IMPACT);
    renderApp(<CrPage />);
    expect(await screen.findByText("No code system is connected")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Data models" })).toBeNull();
  });

  it("links the author question to the file alone: no blame is kept, so no lines", async () => {
    serveCr({ impact: "done", fromCode: true, user: KENJI.user });
    at("/requests/?cr=CR-1042");
    renderApp(<CrPage />, KENJI);
    const line = (await screen.findByText("From the code:")).closest("p");
    if (!line) throw new Error("no From the code line");
    const link = within(line).getByRole("link", {
      name: "erpnext/selling/commission/basis.py, opens in a new tab",
    });
    expect(link).toHaveAttribute("href", expect.stringContaining("/basis.py") as string);
    expect(line.textContent).not.toMatch(/L\d/);
  });
});
