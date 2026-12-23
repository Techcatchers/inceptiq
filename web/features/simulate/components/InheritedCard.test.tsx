import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Cr } from "@/features/requests/schemas";
import { serveSim } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { simCr, type SimWorld } from "@/test/simulate-api";
import { GenericSimulate } from "./GenericSimulate";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

function show(world: SimWorld) {
  at("/requests/?cr=CR-1061&tab=simulate");
  renderApp(<GenericSimulate id="CR-1061" cr={Cr.parse(simCr(world))} />, {
    user: "sofia.lindqvist",
    role: "admin",
  });
}

const inherited = () => screen.findByRole("heading", { name: "From CR-1042's contract v2" });

describe("a signed contract's cases on Simulate", () => {
  it("gives them their own card, grouped Changed, The same and Left out, the amber row first", async () => {
    show(serveSim({ inherited: "mixed" }));
    const card = (await inherited()).closest<HTMLElement>("[data-variant]") ?? document.body;
    expect(
      within(card).getByText(
        "ERPNext · 6 signed scenarios · signed by Finance and Sales Operations",
      ),
    ).toBeInTheDocument();
    expect(within(card).getByRole("list", { name: /^Results against/ })).toHaveTextContent(
      "1 not explained1 changed, explained2 the same2 left out",
    );
    const table = within(card).getByRole("table", {
      name: /^Scenarios from CR-1042's contract v2/,
    });
    const groups = within(table)
      .getAllByRole("rowheader")
      .map((h) => h.getAttribute("aria-label"));
    expect(groups).toEqual(["Changed, 2", "The same, 2", "Left out, 2"]);
    const rows = within(table)
      .getAllByRole("row")
      .map((r) => r.textContent);
    // The not explained first, then the explained, in the Changed group.
    expect(rows.findIndex((r) => r.includes("I-04"))).toBeLessThan(
      rows.findIndex((r) => r.includes("I-03")),
    );
    const amber = within(table).getByText("Changed · not explained by this request's decisions");
    expect(amber).toHaveClass("text-warning");
    const i04 = amber.closest("tr");
    expect(i04).toHaveTextContent("I-04 · An invoice split across two linesWas S7 in CR-1042 v2");
    expect(i04).toHaveTextContent("$470.25");
    expect(i04).toHaveTextContent("$470.24");
    const i03 = within(table).getByText("Was S3 in CR-1042 v2").closest("tr");
    expect(i03).toHaveTextContent("Changed · explainedby D2 and loyalty_cap_cents");
    const s9 = within(table).getByText("Was S9 in CR-1042 v2").closest("tr");
    expect(s9).toHaveTextContent(
      "Credit posted on the payout dateWas S9 in CR-1042 v2Left outThe new record has no credit_posted_on, so this case can't run against the change. It stays named on the contract.",
    );
    // The request's own scenarios table holds none of them.
    const own = screen.getByRole("table", { name: /^Scenarios, with today/ });
    expect(within(own).queryByText(/I-0/)).toBeNull();
  });

  it("adds a line to the run summary, whose See them moves focus to the card", async () => {
    show(serveSim({ inherited: "mixed" }));
    const heading = await inherited();
    // The headline and tally count the request's own scenarios only: the card counts the rest.
    expect(screen.getByRole("heading", { name: /^PROTOLAB ran 3 times/ })).toHaveTextContent(
      "PROTOLAB ran 3 times · results agree on 4 of 6 scenarios",
    );
    expect(screen.getByRole("list", { name: "Agreement" })).toHaveTextContent(
      "4 agree 3/31 by majority 2/31 the runs disagree on, left out of the contract",
    );
    expect(screen.getByText(/^4 cases from CR-1042's contract v2:/).closest("p")).toHaveTextContent(
      "4 cases from CR-1042's contract v2: 2 the same, 2 changed, and 1 of those not explained by this request's decisions · 2 left out. See them",
    );
    expect(screen.getByText(/4 from CR-1042's contract v2/)).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "See the cases from CR-1042's contract v2" }),
    );
    await waitFor(() => {
      expect(heading).toHaveFocus();
    });
  });

  it("shows only the Left out group when no signed case could run", async () => {
    show(serveSim({ inherited: "left-only" }));
    const heading = await screen.findByRole("heading", { name: "From CR-1042's contract v2" });
    const card = heading.closest<HTMLElement>("[data-variant]") ?? document.body;
    expect(
      within(card)
        .getAllByRole("rowheader")
        .map((h) => h.getAttribute("aria-label")),
    ).toEqual(["Left out, 2"]);
    expect(within(card).getByText(/It shares no output with this change\./)).toBeInTheDocument();
  });

  it("isn't shown while PROTOLAB runs again, though the results on screen hold the cases", async () => {
    show(serveSim({ inherited: "mixed", state: "running" }));
    // The last ok run's results stay up while the new run drafts; they include the signed cases.
    expect(
      await screen.findByRole("table", { name: /^Scenarios, with today/ }),
    ).toBeInTheDocument();
    expect(screen.getByText(/4 from CR-1042's contract v2/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /^From CR-1042/ })).toBeNull();
    expect(screen.queryByText(/cases from CR-1042's contract v2:/)).toBeNull();
  });

  it("isn't shown for a request that follows no signed contract", async () => {
    show(serveSim());
    expect(
      await screen.findByRole("table", { name: /^Scenarios, with today/ }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /^From CR-/ })).toBeNull();
    expect(screen.queryByText(/cases from/)).toBeNull();
  });
});
