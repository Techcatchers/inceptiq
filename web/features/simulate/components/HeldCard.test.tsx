// A simulation that didn't hold (SIM-0027): its card alone at 52rem, in place of
// the results and Approve, each run in words, Run again for whoever may run it, confirmed in place.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import { Cr } from "@/features/requests/schemas";
import { serveSim } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { simCr, type SimWorld } from "@/test/simulate-api";
import { GenericSimulate } from "./GenericSimulate";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

// The fixture runs on 15 Nov and the card says "… ago": pin the clock that evening, so the
// relative time never ages into a date. Only Date is faked, so async waits still run.
beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-11-15T18:00:00Z"));
});
afterAll(() => {
  vi.useRealTimers();
});

const SOFIA = { user: "sofia.lindqvist", role: "admin" as const };
const OLA = { user: "ola.nwosu", role: "viewer" as const };

async function show(over: Partial<SimWorld>, who: typeof SOFIA | typeof OLA = SOFIA) {
  const world = serveSim({ ...over, user: who.user });
  at("/requests/?cr=CR-1061&tab=simulate");
  const approve = vi.fn(() => <p>The approve slot</p>);
  renderApp(<GenericSimulate id="CR-1061" cr={Cr.parse(simCr(world))} approve={approve} />, who);
  const title = await screen.findByRole("heading", { name: "The simulation didn't hold" });
  return { world, approve, card: title.closest<HTMLElement>("[data-variant]") as HTMLElement };
}

describe("the didn't-hold card", () => {
  it("says why and words each run, with no results, flow or Approve", async () => {
    const { card, approve } = await show({ state: "unheld" });
    expect(card).toHaveAttribute("data-variant", "focus");
    expect(card).toHaveTextContent("Only 1 of PROTOLAB's 3 runs finished");
    const runs = within(within(card).getByRole("list", { name: "The runs" })).getAllByRole(
      "listitem",
    );
    expect(runs.map((r) => r.textContent)).toEqual([
      "Run 1workhorse· Didn't finishToday's code stopped with an error on every record it was given: it looked up a field the record doesn't have.Today's code · 8 of 8 records · KeyError",
      "Run 2workhorse· Refused before it ranToday's code read an object the change proposes, which doesn't exist today.Today's code · reads proposed loyalty_tier.customer",
      "Run 3crosscheck· RanIt ran on all 6 scenarios. With no second run to compare it with, its figures aren't shown.",
    ]);
    expect(card).toHaveTextContent(
      "Run again writes all three runs afresh. The 2 decisions you've answered stay as they are.",
    );
    expect(card).toHaveTextContent(/SIM-0027 · 360 sandbox calls · .+ago/);
    expect(within(card).getByText("What the checks said")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /^PROTOLAB ran/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "How the change flows" })).not.toBeInTheDocument();
    expect(screen.queryByText("The approve slot")).not.toBeInTheDocument();
    expect(approve).not.toHaveBeenCalled();
  });

  it("confirms Run again in place: Esc returns focus, Run again shows the drafting card", async () => {
    const { card, world } = await show({ state: "unheld" });
    const user = userEvent.setup();
    const again = within(card).getByRole("button", { name: "Run again" });
    await user.click(again);
    const confirm = within(card).getByRole("group", { name: /Run PROTOLAB again\?/ });
    expect(confirm).toHaveTextContent("It calls the models again, about 2 minutes.");
    expect(within(confirm).getByRole("button", { name: "Run again" })).toHaveFocus();
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(within(card).getByRole("button", { name: "Run again" })).toHaveFocus();
    });
    await user.click(within(card).getByRole("button", { name: "Run again" }));
    await user.click(within(card).getByRole("button", { name: "Run again" }));
    expect(await screen.findByText("PROTOLAB is simulating")).toHaveFocus();
    expect(world.reruns).toBe(1);
    expect(
      screen.queryByRole("heading", { name: "The simulation didn't hold" }),
    ).not.toBeInTheDocument();
  });

  it("tells anyone who can't run it who can, with no button and no checks", async () => {
    const { card } = await show({ state: "unheld" }, OLA);
    expect(card).toHaveTextContent(
      "Sofia Lindqvist, who raised this request, or an admin can run it again. The 2 answered decisions stay as they are.",
    );
    expect(within(card).queryByRole("button", { name: "Run again" })).not.toBeInTheDocument();
    expect(within(card).queryByText("What the checks said")).not.toBeInTheDocument();
  });

  it("says when all three ran but agreed on nothing", async () => {
    const { card } = await show({ state: "unheld-agree" });
    expect(card).toHaveTextContent(
      "All 3 runs finished, but they agree on none of the 6 scenarios",
    );
    expect(within(card).getAllByText("· Ran")).toHaveLength(3);
    expect(within(card).queryByText("What the checks said")).not.toBeInTheDocument();
  });
});
