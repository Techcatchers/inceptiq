// How the change flows on CR-1061's Simulate tab: The rule by default, with its
// decision tags' popovers and, from PROTOLAB 0.4.0, branch conditions and assumed params; The code
// path in the URL (&flow=code); and Trace one scenario (&trace=).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { Cr } from "@/features/requests/schemas";
import { serveSim } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { simCr, type SimWorld } from "@/test/simulate-api";
import { GenericSimulate } from "./GenericSimulate";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.replace.mockClear();
});

const URL = "/requests/?cr=CR-1061&tab=simulate";

async function show(over: Partial<SimWorld> = {}, url = URL) {
  const world = serveSim(over);
  at(url);
  renderApp(<GenericSimulate id="CR-1061" cr={Cr.parse(simCr(world))} />, {
    user: "sofia.lindqvist",
    role: "admin",
  });
  await screen.findByRole("heading", { name: /^PROTOLAB ran 3 times/ });
  return (
    await screen.findByRole("heading", { name: "How the change flows" })
  ).closest<HTMLElement>("[data-variant]") as HTMLElement;
}

// The fixture's decisions are from 15 Nov and the popover says "… ago": pin the clock that
// evening, so the relative time never ages into a date. Only Date is faked.
beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-11-15T18:00:00Z"));
});
afterAll(() => {
  vi.useRealTimers();
});

describe("how the change flows", () => {
  it("opens on The rule: Today and After per system, with the cite's lines and the file once", async () => {
    const card = await show();
    expect(within(card).getByRole("tab", { name: "The rule" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(card).toHaveTextContent(
      "In run 1's words for the code it ran in ERPNext, uat-db and IQ Revenue Plan; line numbers are in erpnext/accounts/doctype/pricing_rule/pricing_rule.py.",
    );
    const step = document.getElementById("rule-erp-a1");
    expect(step).toHaveTextContent(/Takes 5% off the order/);
    expect(step).toHaveTextContent("pricing_rule.py, L413–L414");
    expect(card).not.toHaveTextContent("When the order is in euros");
    expect(within(card).getAllByRole("heading", { name: "After the change" })).toHaveLength(3);
  });

  it("leads a branch with its condition, and tags an assumed param", async () => {
    const card = await show({ branches: true });
    const step = document.getElementById("rule-erp-a2");
    expect(step).toHaveTextContent(/^2When the order is in euros/);
    await userEvent.click(within(card).getByRole("button", { name: "Assumed: eur orders" }));
    const pop = await screen.findByRole("dialog", { name: "Assumed, not decided" });
    expect(pop).toHaveTextContent("no discount");
    expect(pop).toHaveTextContent("eur_orders");
  });

  it("opens a decision in a popover; Esc closes it and returns focus to the tag", async () => {
    const card = await show();
    const user = userEvent.setup();
    const [tag] = await within(card).findAllByRole("button", {
      name: "D1: A customer with at least one earlier paid order.",
    });
    if (!tag) throw new Error("no D1 tag");
    expect(tag).toHaveAttribute("aria-expanded", "false");
    await user.click(tag);
    const pop = await screen.findByRole("dialog", { name: "D1" });
    expect(pop).toHaveTextContent("Who counts as a repeat customer?");
    expect(pop).toHaveTextContent(/Answered by Sofia Lindqvist · .+ago · Open in Conversation/);
    expect(within(pop).getByRole("link", { name: "Open in Conversation" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1061&tab=conversation",
    );
    expect(within(pop).getByRole("button", { name: "Close" })).toHaveFocus();
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "D1" })).not.toBeInTheDocument();
    });
    await waitFor(() => {
      expect(tag).toHaveFocus();
    });
  });

  it("shows no answer for a decision LOGIQ asked again, a later entry having it undecided", async () => {
    const card = await show({ reasked: true });
    expect(
      await within(card).findAllByRole("button", { name: /^D2: / }, { timeout: 3000 }),
    ).not.toHaveLength(0);
    expect(within(card).queryByRole("button", { name: /^D1: / })).not.toBeInTheDocument();
  });

  it("keeps The code path in the URL", async () => {
    const card = await show();
    await userEvent.click(within(card).getByRole("tab", { name: "The code path" }));
    expect(nav.replace).toHaveBeenLastCalledWith(`${URL}&flow=code`, { scroll: false });
  });

  it("shows the code path in call order: Changed, New step, No change, and where the draft lands", async () => {
    const card = await show({}, `${URL}&flow=code`);
    expect(card).toHaveTextContent(
      "From the code index at each system's commit, and run 1's draft.",
    );
    const table = within(card).getByRole("table", { name: "ERPNext's code path, in call order" });
    const rows = within(table).getAllByRole("row");
    expect(rows.map((r) => within(r).queryByRole("rowheader")?.textContent ?? "head")).toEqual([
      "head",
      "apply_price_discount_rulepricing_rule.py L412–L447",
      "is_repeat_customerNot in the code yet",
      "get_pricing_rule_for_itempricing_rule.py L298–L340",
    ]);
    expect(rows[1]).toHaveTextContent(
      "After: ChangedTakes args.customer too, changes at L415, L416 and L417, and calls a new step at L415.",
    );
    expect(rows[2]).toHaveTextContent("Today: Doesn't exist today");
    expect(rows[2]).toHaveTextContent(
      "New stepCalled at L415 by the draft, which doesn't define it: a developer writes it.Reads the new loyalty_tier.customer",
    );
    expect(rows[3]).toHaveTextContent("Called at L430.");
    expect(rows[3]).toHaveTextContent("No change");
    expect(card).toHaveTextContent(
      "Where the draft lands: pricing_rule.py, in apply_price_discount_rule, at L415 and L417. It isn't applied.",
    );
    const plan = within(card).getByRole("table", {
      name: "IQ Revenue Plan's code path, in call order",
    });
    expect(plan).toHaveTextContent("Gross Price - Volume Discount");
    const user = userEvent.setup();
    await user.click(
      within(rows[1] as HTMLElement).getByRole("button", { name: "Rule step 1, today" }),
    );
    expect(nav.replace).toHaveBeenLastCalledWith(URL, { scroll: false });
    await user.click(
      within(card).getAllByRole("button", { name: "View the draft" })[0] as HTMLElement,
    );
    expect(nav.replace).toHaveBeenLastCalledWith(`${URL}&flow=code&code=erp`, { scroll: false });
  });

  it("traces one scenario, kept in the URL, saying where a system didn't run", async () => {
    const card = await show();
    const toggle = within(card).getByRole("button", { name: "Trace one scenario" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(toggle);
    expect(nav.replace).toHaveBeenLastCalledWith(`${URL}&trace=S5`, { scroll: false });
  });

  it("opens the trace a link names (&trace=s11), today and after, then the outputs", async () => {
    const card = await show({}, `${URL}&trace=s11`);
    expect(within(card).getByRole("button", { name: "Trace one scenario" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(within(card).getByLabelText("Scenario")).toHaveValue("S11");
    expect(card).toHaveTextContent("1Repeat customerYes2Loyalty discountNot set");
    expect(card).toHaveTextContent(
      "This scenario didn't run for IQ Revenue Plan, so there's no trace.",
    );
    expect(card).toHaveTextContent(
      "Every value is from running the code in the sandbox: run 1's trace.",
    );
    await userEvent.selectOptions(within(card).getByLabelText("Scenario"), "S5");
    expect(nav.replace).toHaveBeenLastCalledWith(`${URL}&trace=S5`, { scroll: false });
  });
});
