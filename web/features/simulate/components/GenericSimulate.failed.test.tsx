// The generic Simulate tab on a fresh load (split from GenericSimulate.test.tsx): the API's
// `last_ok_id` brings back the last ok results under a failed or running run, and an admin sees why
// the frame was refused, below the banner.
import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { Cr } from "@/features/requests/schemas";
import { logClientError } from "@/lib/log";
import { serveSim, server } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { simCr, type SimWorld } from "@/test/simulate-api";
import { GenericSimulate } from "./GenericSimulate";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);
vi.mock("@/lib/log", () => ({ logClientError: vi.fn() }));

const SOFIA = { user: "sofia.lindqvist", role: "admin" as const };
const LENA = { user: "lena.brandt", role: "editor" as const };
const WHY = "Why PROTOLAB's run was refused";
// Two reads (the run, then its last ok one) and the full results: give it the poll's margin.
const SLOW = { timeout: 4000 };

function show(world: SimWorld, who: { user: string; role: "admin" | "editor" } = SOFIA) {
  at("/requests/?cr=CR-1061&tab=simulate");
  const approve = vi.fn(() => <p>The approve slot</p>);
  renderApp(<GenericSimulate id="CR-1061" cr={Cr.parse(simCr(world))} approve={approve} />, who);
  return approve;
}

/** What the approve slot was last called with: stale, running, and the simulation's ID. */
function slot(approve: ReturnType<typeof show>) {
  const [state] = (approve.mock.lastCall ?? []) as unknown as [
    { stale: boolean; running: boolean; sim: { id: string } },
  ];
  return { stale: state.stale, running: state.running, sim: state.sim.id };
}

describe("the generic Simulate tab on a fresh load", () => {
  it("after a failure, still shows the last ok results, chipped Stale, for the approve card", async () => {
    const approve = show(serveSim({ state: "error" }));
    expect(await screen.findByText(/^Stale ·/, {}, SLOW)).toBeInTheDocument();
    expect(screen.getByText(/A model didn't answer\./)).toBeInTheDocument();
    expect(screen.getByText(/The results below are from the last run that finished/)).toBeVisible();
    expect(screen.getByRole("heading", { name: /^PROTOLAB ran 3 times/ })).toBeInTheDocument();
    expect(slot(approve)).toEqual({ stale: true, running: false, sim: "SIM-0007" });
  });

  it("while running, shows the last ok results under the drafting card", async () => {
    const approve = show(serveSim({ state: "running" }));
    expect(
      await screen.findByRole("heading", { name: /^PROTOLAB ran 3 times/ }, SLOW),
    ).toBeInTheDocument();
    expect(screen.getByText("PROTOLAB is simulating")).toBeInTheDocument();
    expect(slot(approve)).toEqual({ stale: false, running: true, sim: "SIM-0007" });
  });

  it("shows only the failure when no run ever finished", async () => {
    const approve = show(serveSim({ state: "error", everOk: false }));
    expect(await screen.findByText(/There are no results to show yet/)).toBeInTheDocument();
    expect(screen.queryByText(/^Stale ·/)).not.toBeInTheDocument();
    expect(slot(approve)).toEqual({ stale: true, running: false, sim: "SIM-0009" });
  });

  it("logs a failed read of the last ok one, and shows only the failure", async () => {
    const world = serveSim({ state: "error" });
    server.use(
      http.get("/api/crs/CR-1061/simulation", ({ request }) =>
        new URL(request.url).searchParams.has("simulation_id")
          ? HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 })
          : undefined,
      ),
    );
    show(world);
    expect(await screen.findByText(/There are no results to show yet/)).toBeInTheDocument();
    await waitFor(() => {
      expect(vi.mocked(logClientError).mock.calls.at(-1)?.[1]).toBe("simulate.last_ok");
    });
    expect(screen.queryByText(/^Stale ·/)).not.toBeInTheDocument();
  });

  it("lists a refused frame's reasons for an admin, below the banner, as text only", async () => {
    show(
      serveSim({
        state: "refused-frame",
        refusals: ["cite x wasn't sent", "<b>rate</b> is given twice"],
      }),
    );
    const banner = await screen.findByRole("alert", {}, SLOW);
    expect(banner).toHaveTextContent("PROTOLAB's record definition didn't pass its checks");
    expect(banner).not.toHaveTextContent(WHY);
    const list = screen.getByRole("list", { name: WHY });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["cite x wasn't sent", "<b>rate</b> is given twice"]);
    expect(list.querySelector("b")).toBeNull();
  });

  it("shows an editor, who gets null from the API, no reasons", async () => {
    show(serveSim({ state: "refused-frame", user: LENA.user, refusals: null }), LENA);
    expect(await screen.findByRole("alert", {}, SLOW)).toHaveTextContent(
      "PROTOLAB's record definition didn't pass its checks",
    );
    expect(screen.queryByText(WHY)).not.toBeInTheDocument();
  });
});
