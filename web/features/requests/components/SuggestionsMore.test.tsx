// Show more on Home's suggestions:
// the first 3, then 10 more a press with focus on the first new row and "Showing N of
// M" said politely, the button gone once all show; a held (dismissed) row counts as shown, so nothing
// is pulled up until its hold ends, then the next row fills in; a refreshed set starts at 3 again.
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { manySuggestions, stored, SUGGESTIONS } from "@/test/cr-suggest-api";
import { HomePage } from "./HomePage";
import { UNDO_MS } from "../useUndoWindow";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  vi.useRealTimers();
});

const MANY = manySuggestions(15);
const text = (i: number) => MANY[i]?.text ?? "";
const section = () => screen.getByRole("region", { name: "Suggestions" });
const rows = () => within(section()).getAllByRole("listitem");
const row = (i: number) => screen.getByRole("button", { name: `Suggestion: ${text(i)}` });
const more = () => within(section()).queryByRole("button", { name: "Show more" });
const live = () => within(section()).getByRole("status");
const dismissOf = (i: number) =>
  screen
    .getAllByRole("button", { name: "Dismiss suggestion" })
    .find((b) => b.getAttribute("aria-describedby") === screen.getByText(text(i)).id);

function setup(items = MANY, over: Parameters<typeof serveCr>[0] = {}) {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const world = serveCr({ suggestions: stored({ items }), ...over });
  at("/");
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  renderApp(<HomePage />);
  return { world, user };
}

describe("Home suggestions, Show more", () => {
  it("shows 3, then 10 more a press, focus on the first new row, the count said, then no button", async () => {
    const { user } = setup();
    await screen.findByText(text(0));
    expect(rows()).toHaveLength(3);
    expect(live()).toBeEmptyDOMElement();
    await user.click(more() as HTMLElement);
    expect(rows()).toHaveLength(13);
    expect(row(3)).toHaveFocus();
    expect(live()).toHaveTextContent("Showing 13 of 15");
    await user.click(more() as HTMLElement);
    expect(rows()).toHaveLength(15);
    expect(row(13)).toHaveFocus();
    expect(live()).toHaveTextContent("Showing 15 of 15");
    expect(more()).not.toBeInTheDocument();
  });

  it("has no button with 3 or fewer", async () => {
    setup(SUGGESTIONS.slice(0, 3));
    await screen.findByText(text(0));
    expect(rows()).toHaveLength(3);
    expect(more()).not.toBeInTheDocument();
  });

  it("counts a held row as shown: nothing moves up until the hold ends, then the next fills in", async () => {
    const { user } = setup(SUGGESTIONS.slice(0, 4));
    await screen.findByText(text(0));
    await user.click(dismissOf(1) as HTMLElement);
    // Held in its place: still 3 rows, the 4th still hidden, Show more still there.
    expect(rows()).toHaveLength(3);
    expect(screen.queryByText(text(3))).not.toBeInTheDocument();
    expect(more()).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(UNDO_MS + 100));
    // The limit stays at 3, so the 4th fills in; all 3 left show, so the button goes.
    expect(rows()).toHaveLength(3);
    expect(row(3)).toBeVisible();
    expect(row(2)).toHaveFocus();
    expect(more()).not.toBeInTheDocument();
  });

  it("puts a row back in its place on Undo, the hidden ones still hidden", async () => {
    const { user } = setup();
    await screen.findByText(text(0));
    await user.click(dismissOf(0) as HTMLElement);
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(row(0)).toHaveFocus();
    expect(rows()).toHaveLength(3);
    expect(screen.queryByText(text(3))).not.toBeInTheDocument();
    // Show more after an Undo still adds 10 and focuses the first new row.
    await user.click(more() as HTMLElement);
    expect(rows()).toHaveLength(13);
    expect(row(3)).toHaveFocus();
  });

  it("starts at 3 again when a refreshed set arrives", async () => {
    const { world, user } = setup();
    await screen.findByText(text(0));
    await user.click(more() as HTMLElement);
    expect(rows()).toHaveLength(13);
    await user.click(screen.getByRole("button", { name: "Refresh" }));
    // The old set stays as it was while the new one is prepared.
    expect(rows()).toHaveLength(13);
    world.suggestions = stored({ items: MANY, generated_at: "2026-11-14T16:24:00Z" });
    await act(() => vi.advanceTimersByTimeAsync(5_000));
    expect(await screen.findByText("Suggestions updated.")).toBeInTheDocument();
    expect(rows()).toHaveLength(3);
    expect(more()).toBeInTheDocument();
  });
});
