import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { serveContract } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import type { ContractWorld } from "@/test/contract-api";
import { ContractPage } from "./ContractPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const URL = "/requests/contract/?cr=CR-1061";
const TOMAS = { user: "tomas.ferreira", role: "editor" as const };
const SOFIA = { user: "sofia.lindqvist", role: "admin" as const };
const KENJI = { user: "kenji.watanabe", role: "editor" as const };

function show(world: Partial<ContractWorld>, who: { user: string; role: "admin" | "editor" }) {
  const w = serveContract({ user: who.user, ...world });
  at(world.state === "signed" ? `${URL}&tab=conformance` : URL);
  renderApp(<ContractPage />, who);
  return w;
}

const card = async (name: string | RegExp) =>
  (await screen.findByRole("heading", { name })).closest<HTMLElement>("[data-variant]") ??
  document.body;

describe("a contract that changes a signed one (ADR 0015 §5)", () => {
  it("says why each brought-in signer signs, in the header and on the Sign card", async () => {
    show({ memory: "follows" }, TOMAS);
    const sigs = await screen.findByRole("list", { name: "Signatures, pinned to 4be07d2" });
    const finance = within(sigs).getByText("Finance").closest("li");
    expect(finance).toHaveTextContent(
      "Signed CR-1042's contract v2, which changes on I-03 and I-04",
    );
    const sign = await card("Sign v1 for Finance");
    expect(sign).toHaveTextContent(
      "Why Finance signs: you signed CR-1042's contract v2, and this contract changes 2 of its scenarios for ERPNext.",
    );
    const amber = within(sign).getByText(
      "I-04 changes, and none of this request's decisions explains it.",
    );
    expect(amber.closest("p")).toHaveClass("text-warning");
    expect(amber.closest("p")).toHaveTextContent("Sofia Lindqvist approved it as shown.");
    expect(within(sign).getByRole("link", { name: "See the scenario" })).toBeInTheDocument();
  });

  it("reads what v2 signed from the contract, even with the pinned simulation gone", async () => {
    show({ memory: "follows", simGone: true }, TOMAS);
    const inherits = await card("Changes CR-1042's contract v2");
    // Without the simulation the units are unknown, as for the rest of the page: the figure as an
    // output with no unit (grouped, CR-1063), never "–".
    expect(within(inherits).getByText(/^I-04/).closest("tr")).toHaveTextContent(
      "Was S7 in CR-1042 v247,02547,024",
    );
  });

  it("shows what it changes in CR-1042's contract v2, with the same ones behind Show them", async () => {
    show({ memory: "follows" }, TOMAS);
    const inherits = await card("Changes CR-1042's contract v2");
    expect(inherits).toHaveTextContent(
      "Of the 6 scenarios CR-1042 signed for ERPNext, 2 change, 2 stay the same and 2 are left out. This contract asserts all 4 from now on: once it's approved, it replaces ERPNext in CR-1042's contract, and conformance checks ERPNext against this one only.",
    );
    expect(inherits).toHaveTextContent(
      "Sales Operations and Finance signed CR-1042's contract v2, and what they signed changes, so they sign this contract too.",
    );
    const table = within(inherits).getByRole("table");
    // What v2 signed is the contract's own (`expected`, frozen at build).
    expect(await within(table).findByText("$470.25")).toBeInTheDocument();
    expect(inherits).toHaveTextContent(/ERPNext · approved \S/);
    expect(
      within(table).getByText("Credit posted on the payout date").closest("tr"),
    ).toHaveTextContent("Credit posted on the payout dateWas S9 in CR-1042 v2");
    const i04 = within(table).getByText(/^I-04/).closest("tr");
    expect(i04).toHaveTextContent("Was S7 in CR-1042 v2$470.25$470.24");
    expect(i04).toHaveTextContent("Changed · not explained by this request's decisions");
    expect(within(table).getByText(/^I-03/).closest("tr")).toHaveTextContent(
      "Changed · D2 and loyalty_cap_cents",
    );
    expect(within(table).queryByText("Was S1 in CR-1042 v2")).toBeNull();
    expect(table).toHaveTextContent("and 2 the same · I-01, I-02 ·");
    const more = within(table).getByRole("button", { name: "Show them" });
    expect(more).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(more);
    expect(within(table).getByText("Was S1 in CR-1042 v2").closest("tr")).toHaveTextContent(
      "I-01 · Repeat customer, a $900 order",
    );
    expect(within(table).getByRole("button", { name: "Hide the same" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(table).toHaveTextContent(
      "Left out · the new record has no credit_posted_on, so it can't run against this change. CR-1042 v2 stops asserting it for ERPNext once this is approved.",
    );
  });

  it("says when nothing a parent signed changes, or it was approved alone", async () => {
    show({ memory: "same" }, TOMAS);
    expect(
      await screen.findByText(
        "CR-1042's signers don't sign this version: nothing they signed changes.",
      ),
    ).toBeInTheDocument();
    const inherits = await card("Changes CR-1042's contract v2");
    expect(inherits).toHaveTextContent(
      "Nothing CR-1042 signed changes, so its signers don't sign this one.",
    );
    // With nothing changed, three of the same show before the band.
    expect(within(inherits).getByText(/^I-01/)).toBeInTheDocument();
    expect(within(inherits).getByRole("table")).toHaveTextContent("and 1 more the same · I-04");
  });

  it("brings nobody in for a parent its requester approved alone", async () => {
    show({ memory: "alone" }, TOMAS);
    expect(
      await screen.findAllByText(
        "CR-1042 was approved by its requester alone, so nobody signs for it here.",
      ),
    ).toHaveLength(2);
  });

  it("lists the inherited scenarios with their provenance on the Scenarios tab", async () => {
    serveContract({ user: TOMAS.user, memory: "follows" });
    at(`${URL}&tab=scenarios`);
    renderApp(<ContractPage />, TOMAS);
    const row = (await screen.findByText(/^I-03 · /)).closest("tr");
    expect(row).toHaveTextContent("From CR-1042's contract v2");
  });
});

describe("the sign-off hold (ADR 0015 §3)", () => {
  it("gives the requester Run again, confirmed in place, and posts it", async () => {
    const w = show({ memory: "held", canRerun: true }, SOFIA);
    const hold = await card("CR-1058 was approved since you simulated");
    expect(hold).toHaveTextContent("Contract v1 can't close yet.");
    expect(hold).toHaveTextContent(
      "Run again to include CR-1058's cases. Contract v1 is then superseded, its signatures reset, and the request goes back to business review for you to approve again.",
    );
    await userEvent.click(await within(hold).findByRole("button", { name: "Run again" }));
    const confirm = within(hold).getByRole("group", { name: /^Run PROTOLAB again\?/ });
    expect(confirm).toHaveTextContent(
      "Contract v1 is superseded with the reason “Run again to include CR-1058's cases”, and Sales Operations, Engineering and Finance sign the next version.",
    );
    expect(within(confirm).getByRole("button", { name: "Run again" })).toHaveFocus();
    await userEvent.click(within(confirm).getByRole("button", { name: "Keep waiting" }));
    await waitFor(() => {
      expect(within(hold).getByRole("button", { name: "Run again" })).toHaveFocus();
    });
    await userEvent.click(within(hold).getByRole("button", { name: "Run again" }));
    await userEvent.click(
      within(within(hold).getByRole("group")).getByRole("button", { name: "Run again" }),
    );
    await waitFor(() => {
      expect(w.reruns).toBe(1);
    });
    // Focus returns to Run again, and the Overview's own region (not the card's) announces it.
    await waitFor(() => {
      expect(within(hold).getByRole("button", { name: "Run again" })).toHaveFocus();
    });
    const status = await screen.findByText("Running PROTOLAB again");
    expect(status).toHaveAttribute("role", "status");
    expect(hold).not.toContainElement(status);
  });

  it("says where Run again is when the requester can't run it from here", async () => {
    show({ memory: "held" }, SOFIA);
    const hold = await card("CR-1058 was approved since you simulated");
    expect(within(hold).queryByRole("button", { name: "Run again" })).toBeNull();
    expect(hold).not.toHaveTextContent("Run again calls the models again");
    expect(hold).toHaveTextContent("Run again from Simulate.");
    expect(within(hold).getByRole("link", { name: "Simulate" })).toHaveAttribute(
      "href",
      expect.stringContaining("tab=simulate"),
    );
  });

  it("stays hidden on stale baselines alone, until the API holds the close", async () => {
    show({ memory: "staleOnly" }, SOFIA);
    expect(await card(/^Waiting on /)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /approved since you simulated/ })).toBeNull();
  });

  it("joins the Waiting card for everyone else, with no button", async () => {
    show({ memory: "held" }, KENJI);
    const waiting = await card(/^Waiting on Sofia Lindqvist and Finance$/);
    expect(waiting).toHaveTextContent(
      "Sofia Lindqvist runs PROTOLAB again · CR-1058 was approved since this request was simulated",
    );
    expect(within(waiting).queryByRole("button", { name: "Run again" })).toBeNull();
  });
});

describe("a contract a later close replaced (ADR 0015 §6)", () => {
  it("marks the replaced column and its cells, counts only what's checked here, and says where", async () => {
    show({ state: "signed", memory: "replaced" }, TOMAS);
    const title = await screen.findByRole("heading", { name: /^Conformance: / });
    expect(title.textContent).toMatch(/ · ERPNext is checked in CR-1072$/);
    const header = screen.getByRole("columnheader", { name: /ERPNext/ });
    expect(header).toHaveTextContent(/Replaced by CR-1072 v1 · /);
    expect(within(header).getByRole("link", { name: "CR-1072 v1" })).toHaveAttribute(
      "href",
      "/requests/contract/?cr=CR-1072&tab=conformance",
    );
    const replaced = await screen.findAllByRole("button", {
      name: /ERPNext: Replaced by CR-1072 v1, not checked here$/,
    });
    expect(replaced.length).toBeGreaterThan(0);
    expect(screen.getByText(/ERPNext's cells aren't run here/)).toBeInTheDocument();
    expect(replaced).toHaveLength(10);
  });

  it("says where a replaced cell is checked now, in its evidence", async () => {
    serveContract({ user: TOMAS.user, state: "signed", memory: "replaced" });
    at(`${URL}&tab=conformance&cell=S1.erp`);
    renderApp(<ContractPage />, TOMAS);
    const evidence = await card("Evidence");
    expect(evidence).toHaveTextContent("Not checked here · replaced");
    expect(evidence).toHaveTextContent(
      /ERPNext is checked against CR-1072's contract v1 since .+\. Contract v1 keeps what was signed; it just isn't the contract in force for ERPNext\./,
    );
    expect(evidence).toHaveTextContent("Replaced byCR-1072 v1");
    expect(within(evidence).getByRole("link", { name: "CR-1072's contract v1" })).toHaveAttribute(
      "href",
      "/requests/contract/?cr=CR-1072&tab=conformance",
    );
  });

  it("says so on the Overview's touched row", async () => {
    serveContract({ user: TOMAS.user, state: "signed", memory: "replaced" });
    at(URL);
    renderApp(<ContractPage />, TOMAS);
    const row = (await screen.findByText("Replaced by CR-1072's contract v1")).closest("li");
    expect(row).toHaveTextContent(/Checked there since .+\. Its conformance for ERPNext/);
  });
});
