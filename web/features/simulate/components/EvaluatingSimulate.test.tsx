// ADR 0012 §12.15: Simulate while the evaluator scores, on CR-1061's two-run row (test/simulate-
// evaluating.ts). The drafting card stays on top with the evaluator's step; Combined shows the runs'
// results, agreed figures final and everything that depends on the pick marked Provisional; cells the
// runs differ on show both runs' figures, "The evaluator is choosing"; and the Evaluation switch, the
// close calls, the scores finding, Try your own, Keep and Approve are gone. At the finish the view
// swaps in place, Approve returns, and focus moves to the run summary.
import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Cr } from "@/features/requests/schemas";
import { serveSim } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { simCr, type SimWorld } from "@/test/simulate-api";
import { GenericSimulate } from "./GenericSimulate";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const URL = "/requests/?cr=CR-1061&tab=simulate";
const HEADLINE =
  "Two runs · agree on 15 of 18 results · the evaluator is choosing which run to use";

function show(world: SimWorld) {
  at(URL);
  const approve = vi.fn(() => <p>The approve slot</p>);
  renderApp(<GenericSimulate id="CR-1061" cr={Cr.parse(simCr(world))} approve={approve} />, {
    user: "sofia.lindqvist",
    role: "admin",
  });
  return { approve };
}

describe("Simulate while the evaluator scores", () => {
  it("keeps the drafting card on top, its runs done and the evaluator scoring", async () => {
    show(serveSim({ twoRun: "ok", evaluating: Infinity }));
    const card = await screen.findByRole("heading", {
      name: "PROTOLAB is evaluating which run to pick",
    });
    const drafting = card.closest("[data-variant]");
    expect(drafting).not.toBeNull();
    const progress = within(drafting as HTMLElement).getByRole("list", { name: "Progress" });
    expect(progress).toHaveTextContent("Scoring both runs");
    expect(progress).not.toHaveTextContent("Waits for both runs");
  });

  it("shows the results with every pick-dependent block provisional", async () => {
    show(serveSim({ twoRun: "ok", evaluating: Infinity }));
    expect(await screen.findByRole("heading", { name: HEADLINE })).toBeInTheDocument();
    const systems = screen.getByRole("region", { name: /^Systems/ });
    for (const card of within(systems).getAllByRole("article")) {
      // The card's line, then Picked, Today and Change.
      expect(within(card).getAllByText("Provisional").length).toBeGreaterThanOrEqual(4);
      expect(card).toHaveTextContent("The evaluator is choosing which run to use");
      expect(card).toHaveTextContent(/Run \d for now · the evaluator is choosing/);
    }
    const flow = screen.getByRole("region", { name: /^How the change flows/ });
    expect(within(flow).getByText("Provisional")).toBeInTheDocument();
  });

  it("shows both runs' figures where they differ, and a near-agreement as provisional", async () => {
    show(serveSim({ twoRun: "ok", evaluating: Infinity }));
    const scenarios = await screen.findByRole("region", { name: /^Scenarios/ });
    expect(within(scenarios).getAllByText("The evaluator is choosing").length).toBeGreaterThan(0);
    expect(within(scenarios).queryByText("Close call")).toBeNull();
    // One differing output, both runs' figures ("Run 1" stays with its figure).
    expect(scenarios.textContent).toMatch(/Discount: Run\s1\s\$680\.00 · Run\s2\s\$500\.00/);
    expect(within(scenarios).getByText("Runs agree · provisional")).toBeInTheDocument();
  });

  it("marks a near-agreement provisional even when another system's exact agreement is listed first", async () => {
    show(serveSim({ twoRun: "ok", evaluating: Infinity }));
    const scenarios = await screen.findByRole("region", { name: /^Scenarios/ });
    // S1: ERPNext agrees exactly and comes first; the plan agrees only within tolerance.
    const row = within(scenarios).getByText(/^S1 ·/).closest("tr");
    expect(row).not.toBeNull();
    const s1 = within(row as HTMLElement);
    expect(s1.getByText("Runs agree · provisional")).toBeInTheDocument();
    // The plan's After figure carries the tag itself, named since the row has two systems.
    expect(row).toHaveTextContent(/IQ Revenue PlanProvisional/);
  });

  it("hides Evaluation, the close calls, the scores finding, Try your own, Keep and Approve", async () => {
    const { approve } = show(serveSim({ twoRun: "ok", evaluating: Infinity }));
    await screen.findByRole("heading", { name: HEADLINE });
    expect(screen.queryByRole("tab", { name: /Evaluation/ })).toBeNull();
    expect(screen.queryByRole("region", { name: /^Close calls/ })).toBeNull();
    expect(screen.queryByText(/The evaluator's scoring didn't come back/)).toBeNull();
    expect(screen.queryByRole("region", { name: /^Try your own/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Keep/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Try your own|Edit a copy/ })).toBeNull();
    // Approve is never reachable while it evaluates.
    expect(approve).not.toHaveBeenCalled();
    expect(screen.queryByText("The approve slot")).toBeNull();
    expect(screen.queryByRole("button", { name: /Approve/ })).toBeNull();
  });

  it("swaps to the final results in place at the finish: Approve returns, focus on the summary", async () => {
    const { approve } = show(serveSim({ twoRun: "ok", evaluating: 1 }));
    await screen.findByRole("heading", { name: HEADLINE });
    const summary = await screen.findByRole(
      "heading",
      { name: "Two runs · agree on 15 of 18 results · 1 close call, asked" },
      { timeout: 5000 },
    );
    await waitFor(() => {
      expect(summary).toHaveFocus();
    });
    // Announced whoever started the run: the provisional results became final.
    expect(screen.getByRole("status")).toHaveTextContent(/^PROTOLAB finished/);
    expect(screen.queryByText("Provisional")).toBeNull();
    expect(screen.queryByText("The evaluator is choosing")).toBeNull();
    expect(screen.getByRole("tab", { name: /Evaluation/ })).toBeInTheDocument();
    expect(approve).toHaveBeenCalled();
    expect(screen.getByText("The approve slot")).toBeInTheDocument();
  });
});
