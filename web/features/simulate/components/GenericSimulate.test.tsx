import { screen, waitFor, within } from "@testing-library/react";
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
const LENA = { user: "lena.brandt", role: "editor" as const };
const OLA = { user: "ola.nwosu", role: "viewer" as const };

function show(
  world: SimWorld,
  who: { user: string; role: "admin" | "editor" | "viewer" } = {
    user: "sofia.lindqvist",
    role: "admin",
  },
  url = URL,
) {
  at(url);
  const approve = vi.fn(() => <p>The approve slot</p>);
  const view = renderApp(
    <GenericSimulate id="CR-1061" cr={Cr.parse(simCr(world))} approve={approve} />,
    who,
  );
  return { ...view, approve };
}

const summary = () => screen.findByRole("heading", { name: /^PROTOLAB ran 3 times/ });

describe("the generic Simulate tab", () => {
  it("shows the runs, the systems, the structure, the flow and the scenarios, from the API's shape", async () => {
    const { approve } = show(serveSim());
    expect(await summary()).toHaveTextContent(
      "PROTOLAB ran 3 times · results agree on 4 of 6 scenarios",
    );
    const runs = screen.getByRole("list", { name: "The runs" });
    expect(runs).toHaveTextContent("Run 1 · workhorse· sets the figures");
    expect(screen.getByRole("list", { name: "Agreement" })).toHaveTextContent(
      "4 agree 3/31 by majority 2/31 the runs disagree on, left out of the contract",
    );
    expect(
      screen.getByText("Proposed structure in IQ Revenue Plan: the runs disagree"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/2 from uat-db, 2 from IQ Revenue Plan and 2 generated\./),
    ).toBeInTheDocument();
    // The run's time reads relative, whatever its age, with the exact moment on hover.
    const footer = screen.getByText(/SIM-0007 · 132 sandbox calls ·.*\. Every figure/);
    expect(footer.querySelector("time")).toHaveAttribute("title", "15 Nov 2026, 14:34");
    expect(document.getElementById("system-erp")).toHaveTextContent("ERPNext");
    // Two in the system rows, two more over The rule's per-system steps.
    expect(screen.getAllByText("Change target")).toHaveLength(4);
    expect(screen.getByText("Needs a model change")).toBeInTheDocument();
    expect(screen.getByText("Needs a schema change")).toBeInTheDocument();
    expect(
      screen.getByRole("table", { name: "The new objects the change needs" }),
    ).toHaveTextContent("loyalty_tier.customer");
    expect(screen.getByRole("tablist", { name: "Show the flow as" })).toBeInTheDocument();
    const table = screen.getByRole("table", { name: /^Scenarios/ });
    const s1 = within(table).getByText("S1 · Repeat customer, mid-size order").closest("tr");
    expect(s1 ?? undefined).toHaveTextContent("$4,280.00");
    expect(s1 ?? undefined).toHaveTextContent("$4,066.00Discount $214.00");
    expect(s1 ?? undefined).toHaveTextContent("3/3 agree");
    const s11 = within(table).getByText("S11 · An order in euros").closest("tr");
    expect(s11 ?? undefined).toHaveTextContent("–Left out");
    expect(s11 ?? undefined).toHaveTextContent("Runs disagree");
    expect(screen.getByText("0 of 10 kept")).toBeInTheDocument();
    expect(screen.getByText("The approve slot")).toBeInTheDocument();
    expect(approve).toHaveBeenLastCalledWith(
      expect.objectContaining({ stale: false, running: false }),
    );
  });

  it("opens the code compare and Show runs from the URL, and keeps toggles in it", async () => {
    show(serveSim(), undefined, `${URL}&code=erp&scenario=S7`);
    await summary();
    expect(screen.getByRole("region", { name: /^Code patch for ERPNext/ })).toHaveTextContent(
      "is_repeat_customer",
    );
    const runs = screen.getByRole("table", { name: /S7: Net total after the change/ });
    expect(runs).toHaveTextContent("IQ Revenue Plan$17,900.00$17,900.00$18,220.00");
    expect(screen.getByText("Loyalty eligible")).toBeInTheDocument();
    expect(
      screen.getByText("Generated for proposed IQ Revenue Plan.Loyalty Eligible?"),
    ).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /Hide runs for S7/ }));
    expect(nav.replace).toHaveBeenLastCalledWith("/requests/?cr=CR-1061&tab=simulate&code=erp", {
      scroll: false,
    });
    await user.click(screen.getByRole("button", { name: /View formula/ }));
    expect(nav.replace).toHaveBeenLastCalledWith(
      "/requests/?cr=CR-1061&tab=simulate&code=ana&scenario=S7",
      { scroll: false },
    );
    await user.click(screen.getByRole("button", { name: "View DDL for uat-db" }));
    expect(screen.getByRole("region", { name: "The DDL for uat-db" })).toHaveTextContent(
      "New table loyalty_tier",
    );
  });

  it("tries a record, checks its fields, and keeps it", async () => {
    const world = serveSim({ user: LENA.user });
    show(world, LENA);
    await summary();
    expect(screen.queryByRole("button", { name: "Re-run" })).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Add your own record" }));
    expect(screen.queryByLabelText(/Loyalty eligible/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Customer"), "C-0999");
    await user.type(screen.getByLabelText("Total (USD)"), "12,000.5");
    await user.click(screen.getByRole("button", { name: "Run in the sandbox" }));
    expect(screen.getByLabelText("Earlier paid")).toHaveFocus();
    expect(screen.getByText("Enter earlier paid.")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Earlier paid"), "2");
    await user.selectOptions(screen.getByLabelText("Currency"), "USD");
    await user.click(screen.getByRole("button", { name: "Run in the sandbox" }));
    const tried = await screen.findByRole("table", { name: "Your records and their results" });
    expect(tried).toHaveTextContent("Y1 · Your record");
    expect(tried).toHaveTextContent("Tried by you");
    expect(tried).toHaveTextContent("$12,000.50");
    expect(tried).toHaveTextContent("$11,500.50");
    expect(screen.getByRole("status")).toHaveTextContent(
      "Ran Y1 in the sandbox: after the change Net total $11,500.50, Discount $500.00, 3/3 agree.",
    );
    await user.click(screen.getByRole("button", { name: /Keep this scenario/ }));
    expect(await screen.findByText("PROTOLAB is simulating")).toHaveFocus();
    expect(world.keptBodies).toEqual([
      {
        record: { customer: "C-0999", earlier_paid: 2, total_cents: 1200050, currency: "USD" },
        kind: "normal",
        title: "Your record",
        simulation_id: "SIM-0007",
      },
    ]);
  });

  it("says calmly when the sandbox is down or too slow, and tries again", async () => {
    const world = serveSim({ user: LENA.user, tryDown: 504 });
    show(world, LENA, `${URL}&scenario=S8`);
    await summary();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Edit a copy" }));
    await user.click(screen.getByRole("button", { name: "Run in the sandbox" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Running this record took longer than 20 seconds. Nothing was stored; your record is still here.",
    );
    world.tryDown = null;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(
      await screen.findByRole("table", { name: "Your records and their results" }),
    ).toHaveTextContent("Y1 · A copy of S8");
  });

  it("confirms Keep in place while a contract is in sign-off", async () => {
    const world = serveSim({ signoff: true, user: LENA.user });
    show(world, LENA, `${URL}&scenario=S8`);
    await summary();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Edit a copy" }));
    expect(screen.getByText("A copy of S8", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByLabelText("Total (USD)")).toHaveValue("3100.00");
    await user.click(screen.getByRole("button", { name: "Run in the sandbox" }));
    await user.click(await screen.findByRole("button", { name: /Keep this scenario/ }));
    const confirm = screen.getByRole("group", { name: /This adds Y1 to the contract/ });
    expect(confirm).toHaveTextContent("Contract v1 is in sign-off: signatures reset");
    expect(screen.getByRole("button", { name: "Keep Y1" })).toHaveFocus();
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Keep this scenario/ })).toHaveFocus();
    });
    expect(world.keptBodies).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: /Keep this scenario/ }));
    await user.click(screen.getByRole("button", { name: "Keep Y1" }));
    await screen.findByText("PROTOLAB is simulating");
    expect(world.keptBodies).toHaveLength(1);
  });

  it("offers no copy of a row read from a connected source", async () => {
    show(serveSim({ user: LENA.user }), LENA, `${URL}&scenario=S1`);
    await summary();
    expect(screen.queryByRole("button", { name: "Edit a copy" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add your own record" })).toBeInTheDocument();
  });

  it("disables Keep at 10 of 10 and removes a kept scenario", async () => {
    const world = serveSim({ kept: 10, signoff: true, user: LENA.user });
    show(world, LENA, `${URL}&scenario=K-a1b2c3d0`);
    await summary();
    expect(screen.getByText("10 of 10 kept")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Add your own record" }));
    await user.type(screen.getByLabelText("Earlier paid"), "0");
    await user.type(screen.getByLabelText("Total (USD)"), "10");
    await user.selectOptions(screen.getByLabelText("Currency"), "EUR");
    await user.type(screen.getByLabelText("Customer"), "C-1");
    await user.click(screen.getByRole("button", { name: "Run in the sandbox" }));
    expect(await screen.findByRole("button", { name: /Keep this scenario/ })).toBeDisabled();
    expect(
      screen.getByText("10 of 10 kept. Remove one from Scenarios to keep another."),
    ).toBeInTheDocument();
    expect(
      within(screen.getByRole("table", { name: /^Scenarios/ })).getAllByText(
        "Added by Sofia Lindqvist",
      ).length,
    ).toBe(11);
    await user.click(screen.getByRole("button", { name: "Remove K-a1b2c3d0" }));
    expect(
      screen.getByRole("group", { name: /This removes K-a1b2c3d0 from the contract/ }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Remove K-a1b2c3d0" }));
    await screen.findByText("PROTOLAB is simulating");
    expect(world.removed).toEqual([`kept:CR-1061:a1b2c3d0${"0".repeat(56)}`]);
  });

  it("points to LOGIQ's question when the runs read an undecided rule differently", async () => {
    show(serveSim({ state: "disagree" }));
    await summary();
    expect(await screen.findByText("What makes a customer a repeat customer?")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Answer D1" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1061&tab=foryou",
    );
    expect(screen.getAllByRole("link", { name: "LOGIQ asked D1" }).length).toBeGreaterThan(0);
  });

  it("says when a run didn't run everywhere, as a finding", async () => {
    show(serveSim({ state: "refused" }));
    expect(await summary()).toHaveTextContent("run 3 didn't run everywhere");
    expect(screen.getByRole("list", { name: "Findings" })).toHaveTextContent(
      "Run 3 didn't run everywhere: execution.",
    );
    expect(screen.getAllByText("2 of 3 ran · agree").length).toBeGreaterThan(0);
  });

  it("shows no logic found as a finding, with Connect a system and Re-run", async () => {
    show(serveSim({ state: "no_logic" }));
    expect(await screen.findByText("No logic found for this requirement")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "What it read" })).toHaveTextContent(
      "erpnext at a41c9e2",
    );
    expect(screen.getByRole("link", { name: "Connect a system" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Re-run" })).toBeInTheDocument();
  });

  it("drafts with a timer and skeletons before any result", async () => {
    const { approve } = show(serveSim({ state: "running", user: OLA.user }), OLA);
    expect(await screen.findByText("PROTOLAB is simulating")).toBeInTheDocument();
    expect(screen.getByRole("timer")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Progress" })).not.toBeInTheDocument();
    expect(approve).toHaveBeenLastCalledWith(expect.objectContaining({ running: true }));
  });

  it("keeps the last results, chipped Stale, after a run fails", async () => {
    const world = serveSim({ state: "running" });
    const { approve } = show(world);
    await screen.findByText("PROTOLAB is simulating");
    world.state = "error"; // read on the next poll, 2 s on
    expect(
      (
        await screen.findByText(/PROTOLAB's run didn't finish/, {}, { timeout: 4000 })
      ).querySelector("time"),
    ).toHaveAttribute("title", "15 Nov 2026, 15:02");
    expect(screen.getByText("A model didn't answer.", { exact: false })).toBeInTheDocument();
    expect(screen.getByText(/^Stale ·/).querySelector("time")).toHaveAttribute(
      "title",
      "15 Nov 2026, 14:34",
    );
    expect(approve).toHaveBeenLastCalledWith(expect.objectContaining({ stale: true }));
  });

  it("gives a viewer the state only, and a run with no code path The rule alone", async () => {
    show(serveSim({ bare: true, user: OLA.user }), OLA);
    await summary();
    expect(screen.queryByRole("button", { name: "Re-run" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add your own record" })).toBeInTheDocument();
    expect(screen.queryByText("Proposed structure")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "How the change flows" })).toBeInTheDocument();
    expect(screen.queryByRole("tablist", { name: "Show the flow as" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Trace one scenario" })).not.toBeInTheDocument();
  });

  it("says when PROTOLAB hasn't started, and when the simulation didn't load", async () => {
    show(serveSim({ state: "none" }));
    expect(
      await screen.findByText("PROTOLAB hasn't simulated this request yet"),
    ).toBeInTheDocument();
  });

  it("offers a retry when the simulation didn't load", async () => {
    show(serveSim({ state: "fail" }));
    expect(await screen.findByText("The simulation didn't load")).toBeInTheDocument();
  });
  it("offers Keep and Remove only in business review or sign-off", async () => {
    show(
      serveSim({ user: LENA.user, kept: 1, status: "approved_for_dev" }),
      LENA,
      `${URL}&scenario=K-a1b2c3d0`,
    );
    await summary();
    expect(screen.queryByRole("button", { name: /^Remove/ })).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Add your own record" }));
    await user.type(screen.getByLabelText("Customer"), "C-1");
    await user.type(screen.getByLabelText("Earlier paid"), "1");
    await user.type(screen.getByLabelText("Total (USD)"), "100");
    await user.selectOptions(screen.getByLabelText("Currency"), "USD");
    await user.click(screen.getByRole("button", { name: "Run in the sandbox" }));
    await screen.findByRole("table", { name: "Your records and their results" });
    expect(screen.queryByRole("button", { name: /Keep this scenario/ })).not.toBeInTheDocument();
  });
});
