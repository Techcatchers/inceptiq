import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serveContract } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { ContractPage } from "./ContractPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const URL = "/requests/contract/?cr=CR-1061";
const TOMAS = { user: "tomas.ferreira", role: "editor" as const };
const KENJI = { user: "kenji.watanabe", role: "editor" as const };
const OLA = { user: "ola.nwosu", role: "viewer" as const };

afterEach(() => {
  vi.useRealTimers();
});

/** Fake timers that user-event can drive, for the 10-second Undo window. */
function clock() {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  return userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });
}

describe("the contract page", () => {
  it("asks Finance's sign-off person to sign v1, from the real API's shape", async () => {
    serveContract({ state: "signing" });
    at(URL);
    renderApp(<ContractPage />, TOMAS);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Behaviour contract v1" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Overview.*1 needs you/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Scenarios.*10 \+ 1 left out/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Conformance.*not run/ })).toBeInTheDocument();
    const sigs = screen.getByRole("list", { name: "Signatures, pinned to 4be07d2" });
    expect(sigs).toHaveTextContent("Sales Operations signed by Aisha Karim 14:52");
    expect(sigs).toHaveTextContent("Finance waiting");
    expect(sigs).not.toHaveTextContent(/consulted|\b[a-z]+-(owner|head|lead)\b/);
    expect(
      await screen.findByText(
        "SIM-0007 · the runs' majority; run 1 breaks ties · code c91f3a0 · 9 of 11 scenarios agree 3/3, 1 left out",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Touches 3 systems · changes 2 · not touched: HubSpot, Microsoft 365"),
    ).toBeInTheDocument();
    const card = screen
      .getByRole("heading", { name: "Sign v1 for Finance" })
      .closest("[data-variant]");
    expect(card).not.toHaveTextContent("Sign for");
    expect(card).not.toHaveTextContent("personally");
    expect(card).toHaveTextContent("You're signing for changes in ERPNext and IQ Revenue Plan.");
    expect(card).toHaveTextContent("One scenario isn't in what you sign: S11 · An order in euros.");
    expect(screen.queryByText(/assumed, not decided/)).not.toBeInTheDocument();
    // This version pins no flow: the card says what will show.
    expect(screen.getByText("Nothing to show yet")).toBeInTheDocument();
  });

  it("holds a signature 10 seconds: Undo returns focus to Sign; then it's sent and focus moves on", async () => {
    const user = clock();
    const world = serveContract({ state: "signing" });
    at(URL);
    renderApp(<ContractPage />, TOMAS);
    const sign = await screen.findByRole("button", { name: "Sign v1" });
    await user.click(sign);
    expect(screen.getByText("Signing v1 in 10 s")).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Sign v1" })).toHaveFocus();
    });
    act(() => {
      vi.advanceTimersByTime(11_000);
    });
    expect(world.signed).toBeNull();

    await user.click(screen.getByRole("button", { name: "Sign v1" }));
    act(() => {
      vi.advanceTimersByTime(10_000);
    });
    expect(await screen.findByText("Signed v1 for Finance")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Signed · conformance runs next" })).toHaveFocus();
    });
    expect(world.signed).toEqual({
      version: 1,
      fingerprint: expect.stringMatching(/^4be07d2/) as unknown,
      departments: ["dep_finance"],
    });
  });

  it("sends a held signature at once when the page is left inside the window", async () => {
    const user = clock();
    const world = serveContract({ state: "signing" });
    at(URL);
    const { unmount } = renderApp(<ContractPage />, TOMAS);
    await user.click(await screen.findByRole("button", { name: "Sign v1" }));
    expect(world.signed).toBeNull();
    unmount();
    await waitFor(() => {
      expect(world.signed).toMatchObject({ version: 1, departments: ["dep_finance"] });
    });
  });

  it("says when the version moved while the signature was held, and shows the new one", async () => {
    const user = clock();
    serveContract({ state: "signing", signRefused: 409 });
    at(URL);
    renderApp(<ContractPage />, TOMAS);
    await user.click(await screen.findByRole("button", { name: "Sign v1" }));
    act(() => {
      vi.advanceTimersByTime(10_000);
    });
    const moved = await screen.findByText("v1 changed while you signed: here's v2");
    await waitFor(() => {
      expect(moved.closest("[tabindex='-1']")).toHaveFocus();
    });
    expect(
      await screen.findByRole("heading", { level: 1, name: "Behaviour contract v2" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign v2" })).toBeInTheDocument();
  });

  it("says in plain words that a refused signature wasn't saved, and focuses it", async () => {
    const user = clock();
    serveContract({ state: "signing", signRefused: 403 });
    at(URL);
    renderApp(<ContractPage />, TOMAS);
    await user.click(await screen.findByRole("button", { name: "Sign v1" }));
    act(() => {
      vi.advanceTimersByTime(10_000);
    });
    const refused = await screen.findByText("Your signature wasn't saved");
    expect(
      screen.getByText(
        "Someone else signed for Finance first, or it isn't yours to sign any more. The contract below is as it stands now.",
      ),
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(refused.closest("[tabindex='-1']")).toHaveFocus();
    });
  });

  it("lists a param that's assumed, not decided, on Overview and in the Sign card", async () => {
    serveContract({ state: "signing", assumed: true });
    at(URL);
    renderApp(<ContractPage />, TOMAS);
    const lines = await screen.findAllByText("= 50000 · assumed, not decided", { exact: false });
    expect(lines).toHaveLength(2);
    expect(
      screen.getByRole("heading", { name: "Sign v1 for Finance" }).closest("[data-variant]"),
    ).toHaveTextContent("One value is assumed, not decided");
  });

  it("shows someone who has signed what the version still waits on, with no controls", async () => {
    serveContract({ state: "signing", user: KENJI.user });
    at(URL);
    renderApp(<ContractPage />, KENJI);
    const card = (await screen.findByRole("heading", { name: "Waiting on Finance" })).closest(
      "[data-variant]",
    );
    await waitFor(() => {
      expect(card).toHaveTextContent("Finance Tomás Ferreira signs off · signs v1");
    });
    expect(screen.queryByRole("button", { name: /Sign v1/ })).not.toBeInTheDocument();
  });

  it("leads a signed contract with the checks to fix, and each system's status", async () => {
    serveContract({ state: "signed", user: KENJI.user });
    at(URL);
    renderApp(<ContractPage />, KENJI);
    expect(
      await screen.findByRole("heading", { name: "6 checks to fix · 6 wait for the model change" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/6 fail: D1 on S1, S3, S4 · cap on S5, S6, S7/)).toBeInTheDocument();
    const systems = screen
      .getByRole("heading", { name: "Systems this change touches" })
      .closest("[data-variant]");
    const rows = within(systems as HTMLElement).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("1 function changes · 3 columns read");
    expect(rows[0]).toHaveTextContent("Code patch · 4 assertions");
    expect(rows[0]).toHaveTextContent("4 of 10 pass · 6 fail");
    expect(rows[1]).toHaveTextContent("No matrix column of its own");
    expect(rows[2]).toHaveTextContent("Formula change · Model change · 3 assertions");
    expect(rows[2]).toHaveTextContent("4 of 10 pass · 6 need the model change first");
    expect(
      screen.getByRole("button", { name: "Not touched: HubSpot, Microsoft 365" }),
    ).toBeInTheDocument();
    expect(
      within(rows[0] as HTMLElement).getByRole("link", { name: /Its column\s*for ERPNext/ }),
    ).toHaveAttribute("href", "/requests/contract/?cr=CR-1061&tab=conformance&cell=S1.erp");
  });

  it("shows the pinned flow as The rule and The code path; In the flow switches to the code path", async () => {
    serveContract({ state: "signing", withFlow: true });
    at(`${URL}&flow=code`);
    renderApp(<ContractPage />, TOMAS);
    const table = await screen.findByRole("table", { name: "ERPNext's code path, in call order" });
    expect(table).toHaveTextContent("apply_price_discount_rule");
    expect(screen.getByRole("tab", { name: "The code path" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getAllByRole("link", { name: "View the draft" })[0]).toHaveAttribute(
      "href",
      "/requests/contract/?cr=CR-1061&tab=drafts",
    );
    await userEvent.click(screen.getByRole("tab", { name: "The rule" }));
    expect(nav.replace).toHaveBeenLastCalledWith(expect.not.stringContaining("flow="), {
      scroll: false,
    });
  });

  it("opens a decision from the version's own decisions, not today's conversation", async () => {
    serveContract({ state: "signing", withFlow: true });
    at(URL);
    renderApp(<ContractPage />, TOMAS);
    const [tag] = await screen.findAllByRole(
      "button",
      { name: "D1: A repeat customer has at least 1 earlier paid order." },
      { timeout: 4000 },
    );
    if (!tag) throw new Error("no D1 tag");
    await userEvent.click(tag);
    const pop = await screen.findByRole("dialog", { name: "D1" });
    expect(pop).toHaveTextContent("Who counts as a repeat customer?");
    expect(pop).toHaveTextContent(/Answered by Sofia Lindqvist · /);
    expect(within(pop).getByRole("link", { name: "Open in Decisions" })).toHaveAttribute(
      "href",
      "/requests/contract/?cr=CR-1061&tab=decisions",
    );
  });

  it("outlines a system's code path from In the flow, switching to it", async () => {
    serveContract({ state: "signing", withFlow: true });
    at(URL);
    renderApp(<ContractPage />, TOMAS);
    await userEvent.click(
      await screen.findByRole("link", { name: /^In the flow\s*for ERPNext$/ }, { timeout: 4000 }),
    );
    await waitFor(() => {
      expect(nav.replace).toHaveBeenLastCalledWith(expect.stringContaining("flow=code"), {
        scroll: false,
      });
    });
  });

  it("opens a matrix cell's evidence from the URL, and another cell in place", async () => {
    serveContract({ state: "signed", user: KENJI.user });
    at(`${URL}&tab=conformance&cell=S1.erp`);
    renderApp(<ContractPage />, KENJI);
    expect(
      await screen.findByRole("heading", { name: "Conformance: 8 of 20 pass · 6 not checked" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: "ERPNext change target · code @ a41c9e2" }),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("button", {
        name: "S1 · Repeat customer, mid-size order, ERPNext: Fail · Net total, Discount",
      }),
    ).toHaveAttribute("aria-current", "true");
    expect(screen.getByText("Fail · Net total, Discount differ")).toBeInTheDocument();
    expect(
      screen.getByText(
        /ERPNext today returns Net total \$4,280\.00 · Discount \$0\.00\. The contract expects Net total \$4,066\.00/,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Not checked · the runs disagree")).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", {
        name: /S1 · Repeat customer, mid-size order, IQ Revenue Plan: Not checked · needs the model change first/,
      }),
    );
    expect(nav.replace).toHaveBeenLastCalledWith(expect.stringContaining("cell=S1.ana"), {
      scroll: false,
    });
  });

  it("runs the checks from stored data when nothing is newer: 200, no re-derivation", async () => {
    serveContract({ state: "fixed", user: KENJI.user });
    at(`${URL}&tab=conformance`);
    renderApp(<ContractPage />, KENJI);
    await userEvent.click(await screen.findByRole("button", { name: "Run checks" }));
    expect(await screen.findByText("Checked at 15:40.")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "S1 · Repeat customer, mid-size order, ERPNext: Pass" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/re-derived at/)).toHaveTextContent(
      "ERPNext re-derived at b72e0d1 · 15 Nov, 15:40",
    );
  });

  it("says conformance hasn't run yet, and gives a viewer no Run checks", async () => {
    serveContract({ state: "signing", user: OLA.user });
    at(`${URL}&tab=conformance`);
    renderApp(<ContractPage />, OLA);
    expect(await screen.findByText("Not run yet")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run checks" })).not.toBeInTheDocument();
  });

  it("heads a two-run contract by its picks, and words its left-out case for two runs", async () => {
    serveContract({ state: "signing", twoRun: true });
    at(URL);
    renderApp(<ContractPage />, TOMAS);
    expect(
      await screen.findByText(
        "SIM-0007 · each system from its picked run · code c91f3a0 · 9 of 11 results agree, 1 left out",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/majority|breaks ties|3\/3/)).not.toBeInTheDocument();
    expect(
      await screen.findByText(/Close call: the two runs read IQ Revenue Plan differently/),
    ).toBeInTheDocument();
  });

  it("says a two-run contract's outcomes come from each system's picked run", async () => {
    serveContract({ state: "signing", twoRun: true });
    at(`${URL}&tab=scenarios`);
    renderApp(<ContractPage />, TOMAS);
    expect(
      await screen.findByText("10 scenarios · expected outcomes: from each system's picked run"),
    ).toBeInTheDocument();
  });

  it("says a two-run contract's assertions come from each system's picked run", async () => {
    serveContract({ state: "signing", twoRun: true });
    at(`${URL}&tab=drafts`);
    renderApp(<ContractPage />, TOMAS);
    expect(
      (await screen.findAllByText(/expected values from each system's picked run/)).length,
    ).toBeGreaterThan(0);
    expect(screen.queryByText(/runs' majority/)).not.toBeInTheDocument();
  });

  it("lists the scenarios in the contract, then the one left out with each run's figure", async () => {
    serveContract({ state: "signing" });
    at(`${URL}&tab=scenarios`);
    renderApp(<ContractPage />, TOMAS);
    expect(
      await screen.findByText(
        "10 scenarios · expected outcomes: the runs' majority; run 1 breaks ties",
      ),
    ).toBeInTheDocument();
    const table = screen.getByRole("table", { name: /scenarios in the contract/ });
    expect(within(table).getByRole("columnheader", { name: "Net total" })).toBeInTheDocument();
    expect(within(table).getByRole("row", { name: /S7 · Large order/ })).toHaveTextContent(
      "2/3 agree",
    );
    expect(within(table).getByRole("row", { name: /S1 · Repeat customer/ })).toHaveTextContent(
      "$4,066.00$214.00",
    );
    expect(screen.getByText("Run 3")).toBeInTheDocument();
    expect(screen.getByText("Run 3").closest("li")).toHaveTextContent("$11,970.00 · $630.00");
  });

  it("shows each system's drafts with generic kinds, and a decision with who made it", async () => {
    serveContract({ state: "signing" });
    at(`${URL}&tab=drafts`);
    const { unmount } = renderApp(<ContractPage />, TOMAS);
    expect(
      await screen.findByRole("region", { name: "Code patch for ERPNext: …/pricing_rule.py" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Formula change")).toBeInTheDocument();
    expect(
      screen.getByRole("table", { name: "The proposed structure in uat-db" }),
    ).toHaveTextContent("loyalty_tier.customer");
    expect(
      screen.getByRole("region", { name: /Check query · must return 0 rows for uat-db/ }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Anaplan/)).not.toBeInTheDocument();
    unmount();
    at(`${URL}&tab=decisions`);
    renderApp(<ContractPage />, TOMAS);
    const d2 = (
      await screen.findByRole("heading", {
        name: "A returned order doesn't count as an earlier order.",
      })
    ).closest("[data-variant]");
    expect(d2).toHaveTextContent("Does a returned order count as an earlier order?");
    await waitFor(() => {
      expect(d2).toHaveTextContent("Aisha Karim");
    });
  });

  it("tells a link to v1 that v2 superseded it, and says why in History", async () => {
    serveContract({ state: "v2" });
    at(`${URL}&tab=history&v=1`);
    renderApp(<ContractPage />, TOMAS);
    expect(await screen.findByText("v1 was superseded")).toBeInTheDocument();
    expect(screen.getByText("S12 added by Sofia Lindqvist.")).toBeInTheDocument();
    expect(
      screen.getByText("Superseded at 14:59. Its signatures don't carry over."),
    ).toBeInTheDocument();
    expect(screen.getByText("Reset at 14:59, when S12 was added")).toBeInTheDocument();
  });

  it("shows an undrafted change target's assertions, and a pinned simulation that's gone", async () => {
    serveContract({ state: "signing", bare: true, simGone: true });
    at(URL);
    const { unmount } = renderApp(<ContractPage />, TOMAS);
    expect(
      await screen.findByText(/That simulation can't be found, so its runs aren't shown here\./),
    ).toBeInTheDocument();
    expect(screen.getByText("SIM-0007 · code c91f3a0")).toBeInTheDocument();
    unmount();
    at(`${URL}&tab=drafts`);
    renderApp(<ContractPage />, TOMAS);
    expect(await screen.findByRole("region", { name: "Unit tests for ERPNext" })).toHaveTextContent(
      "assert loyalty_discount(order(4280.00, earlier=3)) == 214.00",
    );
    expect(screen.queryByRole("heading", { name: "Changes" })).not.toBeInTheDocument();
  });

  it("offers Try again when the pinned simulation fails to load", async () => {
    serveContract({ state: "signing", simDown: true });
    at(URL);
    renderApp(<ContractPage />, TOMAS);
    expect(await screen.findByText("SIM-0007's runs didn't load")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("says there's no contract yet, or that the last version was superseded, or that it failed", async () => {
    serveContract({ state: "none" });
    at(URL);
    const first = renderApp(<ContractPage />, TOMAS);
    expect(await screen.findByText("No contract yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Simulate" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1061&tab=simulate",
    );
    first.unmount();
    serveContract({ state: "none", built: true });
    const second = renderApp(<ContractPage />, TOMAS);
    expect(await screen.findByText("v1 was superseded")).toBeInTheDocument();
    expect(screen.getByText(/approves the behaviour again on Simulate/)).toBeInTheDocument();
    second.unmount();
    serveContract({ state: "fail" });
    renderApp(<ContractPage />, TOMAS);
    expect(await screen.findByText("CR-1061's contract didn't load")).toBeInTheDocument();
  });

  it("asks which request when the URL names none", () => {
    at("/requests/contract/");
    renderApp(<ContractPage />, TOMAS);
    expect(screen.getByText("Which request's contract?")).toBeInTheDocument();
  });
});
