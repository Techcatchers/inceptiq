// PROTOLAB's Re-run on CR-1061's Simulate tab, now the stage's (beside Approve the behaviour),
// moved from the run summary's footer: it confirms in place, Esc returns focus to
// Re-run, Run again moves focus to the drafting card, and the run's end is focused and announced;
// the same for the stage's Run again on a simulation that didn't hold; then the gap after Re-run,
// while the API still answers the old run.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { CrPage } from "@/features/requests/components/CrPage";
import { serveSimPage } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const URL = "/requests/?cr=CR-1061&tab=simulate";
const stageBar = () => screen.findByRole("group", { name: "Where CR-1061 is" });
const SLOW = { timeout: 5000 };
/** The drafting card's heading on the tab (the stage says "PROTOLAB is simulating" too). */
const drafting = async () => {
  const found = await screen.findAllByText("PROTOLAB is simulating", {}, SLOW);
  const inTab = found.find((el) => el.closest("[data-variant]"));
  if (!inTab) throw new Error("no drafting card");
  return inTab;
};
const draftingCard = async () =>
  (await drafting()).closest<HTMLElement>("[data-variant]") as HTMLElement;
/** What the page's polite live regions say. */
const announced = () =>
  screen
    .getAllByRole("status")
    .map((s) => s.textContent)
    .join(" | ");

describe("Re-run, from the stage", () => {
  it("confirms in place; Esc returns focus to Re-run; Run again moves focus, then the end is announced", async () => {
    const world = serveSimPage();
    at(URL);
    renderApp(<CrPage />);
    const bar = await stageBar();
    await screen.findByRole("heading", { name: /^PROTOLAB ran 3 times/ }, { timeout: 4000 });
    // Only the stage offers it: the run summary's footer has none.
    expect(screen.getAllByRole("button", { name: "Re-run" })).toHaveLength(1);
    const user = userEvent.setup();
    await user.click(within(bar).getByRole("button", { name: "Re-run" }));
    expect(within(bar).getByRole("button", { name: "Run again" })).toHaveFocus();
    expect(within(bar).getByRole("group", { name: /Run PROTOLAB again\?/ })).toHaveTextContent(
      "These results stay until it finishes",
    );
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(within(bar).getByRole("button", { name: "Re-run" })).toHaveFocus();
    });
    await user.click(within(bar).getByRole("button", { name: "Re-run" }));
    await user.click(within(bar).getByRole("button", { name: "Run again" }));
    expect(await drafting()).toHaveFocus();
    expect(world.reruns).toBe(1);
    expect(within(await draftingCard()).getByRole("timer")).toBeInTheDocument();
    // The last results stay under the drafting card until it finishes; Try your own waits.
    expect(screen.getByRole("heading", { name: /^PROTOLAB ran 3 times/ })).toBeInTheDocument();
    expect(
      screen.getByText("Try your own waits for PROTOLAB to finish a run."),
    ).toBeInTheDocument();
    // The run finishes: focus moves to the run summary's heading, and it's announced.
    world.state = "ok";
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /^PROTOLAB ran 3 times/ })).toHaveFocus();
    }, SLOW);
    expect(announced()).toContain("PROTOLAB finished: PROTOLAB ran 3 times");
  });

  it("moves focus after the stage's Run again on a simulation that didn't hold, and again when it doesn't hold", async () => {
    const world = serveSimPage({ state: "unheld" });
    at(URL);
    renderApp(<CrPage />);
    const bar = await stageBar();
    await screen.findByRole("heading", { name: "The simulation didn't hold" }, SLOW);
    const user = userEvent.setup();
    await user.click(within(bar).getByRole("button", { name: "Run again" }));
    await user.click(within(bar).getByRole("button", { name: "Run again" }));
    expect(await drafting()).toHaveFocus();
    expect(world.reruns).toBe(1);
    world.state = "unheld";
    await waitFor(() => {
      expect(document.getElementById("simulate-held")).toHaveFocus();
    }, SLOW);
    expect(announced()).toContain("PROTOLAB finished, but the simulation didn't hold.");
  });

  it("waits through the gap after Re-run, while the API still answers the old run", async () => {
    const world = serveSimPage({ lag: 1 });
    at(URL);
    renderApp(<CrPage />);
    const bar = await stageBar();
    await screen.findByRole("heading", { name: /^PROTOLAB ran 3 times/ }, { timeout: 4000 });
    const user = userEvent.setup();
    await user.click(within(bar).getByRole("button", { name: "Re-run" }));
    await user.click(within(bar).getByRole("button", { name: "Run again" }));
    expect(
      await screen.findByText("Queued: PROTOLAB starts when the worker picks it up."),
    ).toBeInTheDocument();
    await waitFor(
      () => {
        expect(screen.queryByText(/^Queued:/)).not.toBeInTheDocument();
      },
      { timeout: 5000 },
    );
    expect(world.reruns).toBe(1);
  }, 10_000);
});
