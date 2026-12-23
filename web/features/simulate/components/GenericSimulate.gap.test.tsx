// The generic Simulate tab in the gap after Keep or Remove, before the worker starts the new run
// (split from GenericSimulate.test.tsx, which keeps the rest). The gap after the stage's Re-run is in
// SimulateRerun.test.tsx.
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Cr } from "@/features/requests/schemas";
import { serveSim } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { simCr, type SimWorld } from "@/test/simulate-api";
import { QUEUE_MS } from "../hooks";
import { GenericSimulate } from "./GenericSimulate";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const URL = "/requests/?cr=CR-1061&tab=simulate";
const LENA = { user: "lena.brandt", role: "editor" as const };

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

describe("the generic Simulate tab, in the gap before a new run", () => {
  it("waits through the gap after Keep: queued over the last results, then the new run", async () => {
    const world = serveSim({ user: LENA.user, lag: 2 });
    const { approve } = show(world, LENA);
    await summary();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Add your own record" }));
    await user.type(screen.getByLabelText("Customer"), "C-1");
    await user.type(screen.getByLabelText("Earlier paid"), "1");
    await user.type(screen.getByLabelText("Total (USD)"), "100");
    await user.selectOptions(screen.getByLabelText("Currency"), "USD");
    await user.click(screen.getByRole("button", { name: "Run in the sandbox" }));
    await user.click(await screen.findByRole("button", { name: /Keep this scenario/ }));
    // The API answers 404 until the worker starts the run: queued, the last results behind it.
    expect(
      await screen.findByText("Queued: PROTOLAB starts when the worker picks it up."),
    ).toBeInTheDocument();
    expect(screen.getByText("PROTOLAB is simulating")).toHaveFocus();
    expect(screen.getByRole("heading", { name: /^PROTOLAB ran 3 times/ })).toBeInTheDocument();
    expect(approve).toHaveBeenLastCalledWith(expect.objectContaining({ running: true }));
    // The worker starts it: the running row replaces the queued line.
    await waitFor(
      () => {
        expect(screen.queryByText(/^Queued:/)).not.toBeInTheDocument();
      },
      { timeout: 7000 },
    );
    world.state = "ok";
    const heading = await screen.findByRole(
      "heading",
      { name: "PROTOLAB ran 3 times · results agree on 5 of 7 scenarios" },
      { timeout: 4000 },
    );
    expect(heading).toHaveFocus();
    expect(screen.getByRole("status")).toHaveTextContent(
      "PROTOLAB finished: PROTOLAB ran 3 times · results agree on 5 of 7 scenarios.",
    );
  }, 15_000);

  it("waits through the gap after Remove, and says calmly when the run hasn't started", async () => {
    const world = serveSim({ kept: 1, lag: 99 });
    show(world, undefined, `${URL}&scenario=K-a1b2c3d0`);
    await summary();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Remove K-a1b2c3d0" }));
    expect(screen.getByRole("group", { name: /Remove K-a1b2c3d0\?/ })).toHaveTextContent(
      "PROTOLAB runs again.",
    );
    await user.click(screen.getByRole("button", { name: "Remove K-a1b2c3d0" }));
    expect(await screen.findByText(/^Queued:/)).toBeInTheDocument();
    const now = Date.now();
    const clock = vi.spyOn(Date, "now").mockReturnValue(now + QUEUE_MS + 1_000);
    expect(
      await screen.findByText(/hasn't started after 3 minutes/, {}, { timeout: 4000 }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/^Queued:/)).toBeInTheDocument();
    clock.mockRestore();
  }, 10_000);
});
