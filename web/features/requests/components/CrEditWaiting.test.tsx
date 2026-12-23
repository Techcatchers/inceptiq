// Edit request while the request waits on clarification (the stage's rows 9 and 9b, 19 Nov 2026):
// `kind: "edit"` works as the stage's action or its secondary, primary or not, with or without a
// primary beside it; it opens the editor in place, whose line says what saving does now; and an
// unchanged text's 409 shows under the field.
import { act as flush, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { act, stageAt } from "@/test/stage";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const CR = "/requests/?cr=CR-1042";
const EDITED = "Pay 8% commission on closed deals, net of customer credits, from Q3.";
const SAYS =
  "Saving reads it again from the start; open questions are closed, and answers given stand.";
const banner = () => screen.getByRole("banner");

/** Row 9 for the requester: See the question, then Edit request as the secondary. */
const ROW_9 = stageAt({
  step: "understand",
  state: "action",
  label: "Waiting on answers from Compensation",
  action: act("See the question", { tab: "foryou", primary: true }),
  secondary: act("Edit request", { kind: "edit" }),
});
/** Row 9b below the re-read limit: Edit request is the action, not primary, alone. */
const ROW_9B = stageAt({
  step: "understand",
  state: "action",
  label: "LOGIQ can't tell what kind of change this is",
  action: act("Edit request", { kind: "edit" }),
});

afterEach(() => {
  vi.useRealTimers();
});

describe("Edit request while waiting on clarification", () => {
  it("opens the editor from the stage's secondary, saying what saving does, and saves", async () => {
    const world = serveCr({ waiting: true, crStage: ROW_9 });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(
      await within(await screen.findByRole("banner")).findByRole("button", {
        name: "Edit request",
      }),
    );
    const field = screen.getByRole("textbox", { name: "Request" });
    expect(field).toHaveFocus();
    expect(field).toHaveAccessibleDescription(new RegExp(`^${SAYS}`));
    await user.clear(field);
    await user.type(field, EDITED);
    await user.click(screen.getByRole("button", { name: "Save and run" }));
    await vi.waitFor(() => {
      expect(world.edits).toHaveLength(1);
    });
    expect(world.text).toBe(EDITED);
  });

  it("opens the editor from a non-primary action with no primary beside it", async () => {
    serveCr({ waiting: true, crStage: ROW_9B });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    const edit = await within(await screen.findByRole("banner")).findByRole("button", {
      name: "Edit request",
    });
    expect(within(banner()).getAllByRole("button", { name: "Edit request" })).toHaveLength(1);
    await user.click(edit);
    expect(screen.getByRole("textbox", { name: "Request" })).toHaveFocus();
  });

  it("says inline that an unchanged request reads the same, keeping the editor open", async () => {
    const world = serveCr({ waiting: true, crStage: ROW_9B });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(
      await within(await screen.findByRole("banner")).findByRole("button", {
        name: "Edit request",
      }),
    );
    await user.click(screen.getByRole("button", { name: "Save and run" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Not saved: the request reads the same. Change it, or reply instead.",
    );
    expect(screen.getByRole("textbox", { name: "Request" })).toHaveAttribute(
      "aria-invalid",
      "true",
    );
    expect(world.edits ?? []).toHaveLength(0);
  });

  it("keeps the editor and the draft when an answer starts a re-read: read-only, saying why", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const world = serveCr({ waiting: true, crStage: ROW_9B });
    at(CR);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    renderApp(<CrPage />);
    await user.click(
      await within(await screen.findByRole("banner")).findByRole("button", {
        name: "Edit request",
      }),
    );
    const field = screen.getByRole("textbox", { name: "Request" });
    await user.clear(field);
    await user.type(field, EDITED);
    // An answer arrives and LOGIQ starts reading: the next read says the request can't be edited.
    world.waiting = false;
    world.logiq = "understand";
    await flush(() => vi.advanceTimersByTimeAsync(6_000));
    flush(() => {
      window.dispatchEvent(new Event("focus"));
    });
    expect(
      await screen.findByText(
        "LOGIQ started reading the request, so the request can't be changed now. Your text stays here until you cancel the edit.",
      ),
    ).toHaveAttribute("role", "status");
    const still = screen.getByRole("textbox", { name: "Request" });
    expect(still).toHaveValue(EDITED);
    expect(still).toHaveAttribute("readonly");
    expect(screen.getByRole("button", { name: "Save and run" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Cancel edit" }));
    expect(screen.queryByRole("textbox", { name: "Request" })).toBeNull();
  });
});
