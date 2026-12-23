import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Cr } from "@/features/requests/schemas";
import { serveSim } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { simCr, type SimWorld } from "@/test/simulate-api";
import { GenericSimulate } from "./GenericSimulate";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const URL = "/requests/?cr=CR-1061&tab=simulate";

function show(world: SimWorld, url = URL) {
  at(url);
  const approve = vi.fn(() => <p>The approve slot</p>);
  renderApp(<GenericSimulate id="CR-1061" cr={Cr.parse(simCr(world))} approve={approve} />, {
    user: "sofia.lindqvist",
    role: "admin",
  });
  return { approve };
}

const headline = (name: string | RegExp) => screen.findByRole("heading", { name });

describe("Simulate on a two-run row", () => {
  it("opens on Combined, its sections and one card per picked system", async () => {
    const { approve } = show(serveSim({ twoRun: "ok" }));
    await headline("Two runs · agree on 15 of 18 results · 1 close call, asked");
    expect(screen.getByRole("tab", { name: /Combined/ })).toHaveAttribute("aria-selected", "true");
    const nav = screen.getByRole("navigation", { name: "Sections on this view" });
    expect(
      within(nav)
        .getAllByRole("link")
        .map((l) => l.textContent),
    ).toEqual(["Summary", "Systems3", "Close calls1", "Flow", "Scenarios8", "Try", "Approve"]);
    const systems = screen.getByRole("region", { name: /^Systems/ });
    expect(within(systems).getAllByRole("article")).toHaveLength(2);
    expect(systems).toHaveTextContent("Run 2 · higher on logic, params and edge cases");
    // The approve card sits in its own section, untitled.
    expect(approve).toHaveBeenLastCalledWith(expect.objectContaining({ untitled: true }));
    expect(
      within(screen.getByRole("region", { name: "Approve the behaviour" })).getByText(
        "The approve slot",
      ),
    ).toBeInTheDocument();
  });

  it("shows the close call's two readings and Answer D3 to For you", async () => {
    show(serveSim({ twoRun: "ok" }));
    const calls = await screen.findByRole("region", { name: /^Close calls/ });
    expect(calls).toHaveTextContent(
      "Does the loyalty discount come off before or after the volume discount?",
    );
    expect(within(calls).getByRole("region", { name: "Run 2's reading" })).toHaveTextContent(
      "reads · the higher score",
    );
    // Each run's own After line, as that run wrote it.
    expect(within(calls).getByRole("region", { name: "Run 1's reading" })).toHaveTextContent(
      "Takes the loyalty discount before the volume discount.",
    );
    expect(within(calls).getByRole("region", { name: "Run 2's reading" })).toHaveTextContent(
      "Also takes off the same loyalty discount.",
    );
    expect(within(calls).getByRole("link", { name: "Answer D3" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1061&tab=foryou&at=question%3Aq-d3",
    );
    // Both outputs differ on the close call's cases: each is named.
    expect(within(calls).getByRole("region", { name: "Run 1's reading" })).toHaveTextContent(
      "S11 · Discount",
    );
  });

  it("lists the scenarios the change moves first, the unchanged ones after", async () => {
    show(serveSim({ twoRun: "ok" }));
    await headline("Two runs · agree on 15 of 18 results · 1 close call, asked");
    const table = within(screen.getByRole("region", { name: /^Scenarios/ })).getByRole("table");
    const rows = within(table).getAllByRole("row").slice(1); // the header row aside
    const same = rows.map((r) => /unchanged/.test(r.textContent));
    expect(same).toContain(true); // the fixture holds both kinds
    expect(same.indexOf(true)).toBeGreaterThan(same.lastIndexOf(false)); // moved first
    expect(screen.queryByText(/No scenario.s figures change/)).toBeNull();
  });

  it("toggles the other run's figure on a differing case", async () => {
    show(serveSim({ twoRun: "ok" }));
    const toggle = await screen.findByRole("button", { name: "Show Run 1's figure" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(toggle);
    expect(screen.getByRole("button", { name: "Hide Run 1's figure" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    // Only the discount differs on S7, so that's the figure shown, by name.
    const panel = document.getElementById(toggle.getAttribute("aria-controls") ?? "");
    expect(panel).toHaveTextContent("Run 1: Discount $680.00");
  });

  it("switches to Evaluation in the URL", async () => {
    show(serveSim({ twoRun: "ok" }));
    await userEvent.click(await screen.findByRole("tab", { name: /Evaluation/ }));
    expect(nav.replace).toHaveBeenLastCalledWith(`${URL}&view=evaluation`, { scroll: false });
  });

  it("scores each system's sections on Evaluation, with Higher and the order flip", async () => {
    show(serveSim({ twoRun: "ok" }), `${URL}&view=evaluation`);
    const erp = await screen.findByRole("table", {
      name: "ERPNext: each section's score for each run",
    });
    expect(within(erp).getAllByText("Higher")).toHaveLength(3);
    expect(screen.getByText("Overall: Run 2 scored higher")).toBeInTheDocument();
    expect(screen.getByText("Tie · the score changed with the order")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: /whether it adds coverage/ })).toHaveTextContent(
      "Repeats S1",
    );
    // Each run's own work: the params it read, and its own After line.
    const params = within(erp).getByRole("row", { name: /^Params/ });
    expect(params).toHaveTextContent("cap_cents read, not used");
    expect(params).toHaveTextContent("discount_rate_bp 500 · the request");
    const explanation = within(erp).getByRole("row", { name: /^Explanation/ });
    expect(explanation).toHaveTextContent("at most $500 per customer across their orders");
  });

  it("names who chose an answered close call", async () => {
    show(serveSim({ twoRun: "answered" }));
    await headline("Two runs · agree on 15 of 18 results · the evaluator picked Run 2 for ERPNext");
    expect(screen.getByText("Run 2 · Sofia Lindqvist chose · D3")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: /^Close calls/ })).not.toBeInTheDocument();
  });

  it("says the evaluator's scoring didn't come back, and hides every score", async () => {
    show(serveSim({ twoRun: "noeval" }), `${URL}&view=evaluation`);
    expect(
      (await screen.findAllByText("The evaluator's scoring didn't come back.")).length,
    ).toBeGreaterThan(0);
    expect(screen.queryByText("Higher")).not.toBeInTheDocument();
    expect(screen.getAllByText("Not scored").length).toBeGreaterThan(0);
  });

  it("stands one run alone, with no close calls", async () => {
    show(serveSim({ twoRun: "one" }));
    await headline("One run, not cross-checked · Run 2 didn't finish");
    expect(screen.getByText("Every figure is from Run 1 alone.")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: /^Close calls/ })).not.toBeInTheDocument();
  });

  it("names a refused run's gate on its system", async () => {
    show(serveSim({ twoRun: "refused" }));
    await headline(/ERPNext from one run$/);
    expect(screen.getByText("Refused: out for ERPNext.")).toBeInTheDocument();
  });

  it("keeps an old k = 3 row as it was, with no view switch", async () => {
    show(serveSim());
    await headline(/^PROTOLAB ran 3 times/);
    expect(screen.queryByRole("tab", { name: /Combined/ })).not.toBeInTheDocument();
  });
});
