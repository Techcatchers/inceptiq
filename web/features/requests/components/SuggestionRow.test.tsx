import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serveCr, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { stored, SUGGESTIONS } from "@/test/cr-suggest-api";
import { HomePage } from "./HomePage";
import { UNDO_MS } from "../useUndoWindow";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

/** A note on screen, not its copy in the live region. */
const ON_SCREEN = { ignore: "[role=status], script, style" };

afterEach(() => {
  nav.push.mockClear();
  vi.useRealTimers();
});

const [ONE, TWO] = SUGGESTIONS;
const one = ONE ?? SUGGESTIONS[0];
const name = (text = "") => `Suggestion: ${text}`;
/** Wait on the text (cheap), then find its row by role once. */
async function findRow(text = "") {
  await screen.findByText(text);
  return screen.getByRole("button", { name: name(text) });
}

function setup(over: Parameters<typeof serveCr>[0] = {}) {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const world = serveCr({ suggestions: stored(), ...over });
  at("/");
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  renderApp(<HomePage />);
  return { world, user };
}

const dismissOf = (text = "") =>
  screen
    .getAllByRole("button", { name: "Dismiss suggestion" })
    .find((b) => b.getAttribute("aria-describedby") === screen.getByText(text).id);

describe("Choosing a suggestion", () => {
  it("uses a fresh idempotency key when a suggestion fills the box after a failed send", async () => {
    // BUG (Composer.tsx ~line 94): pick() sets text via React state, not via the textarea's
    // onChange, so setKey(newKey()) never fires and the failed send's key is reused.
    // The backend sees the same Idempotency-Key with different text and answers 422.
    const keys: string[] = [];
    serveCr({ suggestions: stored(), failCreate: true }); // resetHandlers must come first
    server.use(
      http.post("/api/projects/:pid/crs", ({ request }) => {
        keys.push(request.headers.get("idempotency-key") ?? "");
        return undefined; // fall through to the serveCr mock
      }),
    );
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);

    // Type text and send — fails (503).
    const box = await screen.findByRole("textbox", {
      name: "Describe a change in Commission FY27",
    });
    await user.type(box, "Some initial text");
    await user.keyboard("{Enter}");
    await screen.findByText("The request wasn't created");

    // Click a suggestion to fill the box from outside; this does not fire onChange.
    await user.click(await findRow(one?.text));
    expect(box).toHaveValue(one?.text);

    // Send again with the suggestion text; the key SHOULD be fresh but isn't.
    await user.keyboard("{Enter}");
    await vi.waitFor(() => {
      expect(keys).toHaveLength(2);
    });

    expect(keys[0]).not.toBe(""); // first key was sent
    // The two keys must differ — they don't today (the bug).
    expect(keys[0]).not.toBe(keys[1]);
  });

  it("fills the box and says so; nothing is sent until Enter, which carries from_suggestion", async () => {
    serveCr({ suggestions: stored() });
    const bodies: unknown[] = [];
    server.use(
      http.post("/api/projects/:pid/crs", async ({ request }) => {
        bodies.push(await request.clone().json());
        return undefined;
      }),
    );
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    await user.click(await findRow(TWO?.text));
    const box = screen.getByRole("textbox", { name: "Describe a change in Commission FY27" });
    expect(box).toHaveValue(TWO?.text);
    expect(box).toHaveFocus();
    expect(
      screen.getByText(
        "Filled in from a suggestion. Edit it as you like; nothing is sent until you press Enter.",
      ),
    ).toBeVisible();
    expect(bodies).toEqual([]);
    await user.type(box, " Edited.{Enter}");
    await vi.waitFor(() => {
      expect(nav.push).toHaveBeenCalledWith("/requests/?cr=CR-1042&tab=foryou");
    });
    expect(bodies).toEqual([
      {
        text: `${TWO?.text ?? ""} Edited.`,
        from_suggestion: TWO?.id,
        auto_route_departments: [],
        auto_route_people: [],
      },
    ]);
  });

  it("drops the suggestion once the box is cleared", async () => {
    serveCr({ suggestions: stored() });
    const bodies: unknown[] = [];
    server.use(
      http.post("/api/projects/:pid/crs", async ({ request }) => {
        bodies.push(await request.clone().json());
        return undefined;
      }),
    );
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    await user.click(await findRow(one?.text));
    const box = screen.getByRole("textbox", { name: "Describe a change in Commission FY27" });
    await user.clear(box);
    expect(screen.queryByText(/Filled in from a suggestion/)).not.toBeInTheDocument();
    await user.type(box, "Pay 8% on closed deals.{Enter}");
    await vi.waitFor(() => {
      expect(bodies).toEqual([
        { text: "Pay 8% on closed deals.", auto_route_departments: [], auto_route_people: [] },
      ]);
    });
  });
});

describe("Dismissing a suggestion", () => {
  it("holds its place with Undo, which takes focus; Undo restores it and calls DELETE", async () => {
    const { world, user } = setup();
    await findRow(one?.text);
    await user.click(dismissOf(one?.text) as HTMLElement);
    const undo = screen.getByRole("button", { name: "Undo" });
    expect(undo).toHaveFocus();
    expect(screen.getByText("Dismissed")).toBeVisible();
    // It keeps its place as a row of the same list, with no hover: nothing on it but Undo.
    const held = screen.getByText("Dismissed").closest("li");
    expect(held?.parentElement).toBe(
      screen.getAllByRole("button", { name: /^Suggestion:/ })[0]?.closest("ul"),
    );
    expect(held?.className).not.toContain("hover:bg-surface");
    expect(screen.queryByRole("button", { name: name(one?.text) })).not.toBeInTheDocument();
    expect(screen.getByText("Dismissed. Undo is available for a few seconds.")).toBeInTheDocument();
    await vi.waitFor(() => {
      expect(world.dismissed).toEqual([one?.id]);
    });
    await user.click(undo);
    const row = screen.getByRole("button", { name: name(one?.text) });
    expect(row).toHaveFocus();
    expect(screen.getByText("Suggestion restored.")).toBeInTheDocument();
    await vi.waitFor(() => {
      expect(world.dismissed).toEqual([]);
    });
    // The first row is back first, in its place.
    expect(screen.getAllByRole("button", { name: /^Suggestion:/ })[0]).toBe(row);
  });

  it("leaves after 6 s, and focus on Undo moves to the next row", async () => {
    const { user } = setup();
    await findRow(one?.text);
    await user.click(dismissOf(one?.text) as HTMLElement);
    await act(() => vi.advanceTimersByTimeAsync(UNDO_MS - 100));
    expect(screen.getByRole("button", { name: "Undo" })).toBeVisible();
    await act(() => vi.advanceTimersByTimeAsync(200));
    expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: name(TWO?.text) })).toHaveFocus();
    // Still the first 3: the 4th of the 5 filled in.
    expect(screen.getAllByRole("button", { name: /^Suggestion:/ })).toHaveLength(3);
  });

  it("waits while the pointer is over the row", async () => {
    const { user } = setup();
    await findRow(one?.text);
    await user.click(dismissOf(one?.text) as HTMLElement);
    await user.hover(screen.getByText("Dismissed"));
    await act(() => vi.advanceTimersByTimeAsync(UNDO_MS * 2));
    expect(screen.getByRole("button", { name: "Undo" })).toBeVisible();
    await user.unhover(screen.getByText("Dismissed"));
    await act(() => vi.advanceTimersByTimeAsync(UNDO_MS));
    expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
  });

  it("says no suggestions are left once the last goes, and focuses the heading", async () => {
    const { user } = setup({ suggestions: stored({ items: ONE ? [ONE] : [] }) });
    await findRow(one?.text);
    await user.click(dismissOf(one?.text) as HTMLElement);
    await act(() => vi.advanceTimersByTimeAsync(UNDO_MS));
    expect(
      screen.getByText(
        "No suggestions left. New ones come after the next sync that changes your data.",
        ON_SCREEN,
      ),
    ).toBeVisible();
    expect(screen.getByRole("heading", { name: "Suggestions" })).toHaveFocus();
  });

  it("says none are left, never examples, when the last goes and there are no requests", async () => {
    const { user } = setup({ stage: "none", suggestions: stored({ items: ONE ? [ONE] : [] }) });
    await findRow(one?.text);
    await user.click(dismissOf(one?.text) as HTMLElement);
    await act(() => vi.advanceTimersByTimeAsync(UNDO_MS));
    expect(screen.queryByRole("button", { name: /^Example:/ })).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "No suggestions left. New ones come after the next sync that changes your data.",
        ON_SCREEN,
      ),
    ).toBeVisible();
    expect(screen.getByRole("heading", { name: "Suggestions" })).toHaveFocus();
  });

  it("dismisses two rows in quick succession without either interfering", async () => {
    const { world, user } = setup();
    await findRow(one?.text);
    await user.click(dismissOf(one?.text) as HTMLElement);
    // ONE is now Dismissed · Undo; TWO's dismiss is still available.
    await user.click(dismissOf(TWO?.text) as HTMLElement);
    const undos = screen.getAllByRole("button", { name: "Undo" });
    expect(undos).toHaveLength(2);
    await vi.waitFor(() => {
      expect(world.dismissed).toContain(one?.id);
      expect(world.dismissed).toContain(TWO?.id);
    });
    // Both rows are still in the list (as placeholders), not gone yet, and count among the first 3.
    expect(screen.getAllByRole("button", { name: /^Suggestion:/ })).toHaveLength(1);
  });

  it("brings the row back when the dismiss fails, and keeps it dismissed when Undo fails", async () => {
    const { world, user } = setup({ failDismiss: true });
    await findRow(one?.text);
    await user.click(dismissOf(one?.text) as HTMLElement);
    expect(
      await screen.findByText("Couldn't dismiss that one. Try again.", ON_SCREEN),
    ).toBeVisible();
    // Focus was on Undo: it goes to the restored row.
    expect(screen.getByRole("button", { name: name(one?.text) })).toHaveFocus();
    world.failDismiss = false;
    world.failUndo = true;
    await user.click(dismissOf(one?.text) as HTMLElement);
    await vi.waitFor(() => {
      expect(world.dismissed).toEqual([one?.id]);
    });
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByText("Couldn't undo. It stays dismissed.", ON_SCREEN)).toBeVisible();
    expect(screen.queryByRole("button", { name: name(one?.text) })).not.toBeInTheDocument();
    // Focus was on the restored row: it moves to the next one.
    expect(screen.getByRole("button", { name: name(TWO?.text) })).toHaveFocus();
  });

  it("sends a row's dismiss and its undo in order, even when the dismiss is slow", async () => {
    const { world, user } = setup();
    const order: string[] = [];
    let release: () => void = () => undefined;
    const slow = new Promise<void>((resolve) => {
      release = resolve;
    });
    server.use(
      http.post("/api/projects/:pid/suggestions/:sid/dismiss", async () => {
        await slow;
        order.push("POST");
        return undefined;
      }),
      http.delete("/api/projects/:pid/suggestions/:sid/dismiss", () => {
        order.push("DELETE");
        return undefined;
      }),
    );
    await findRow(one?.text);
    await user.click(dismissOf(one?.text) as HTMLElement);
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(order).toEqual([]); // the DELETE waits for the POST
    release();
    await vi.waitFor(() => {
      expect(order).toEqual(["POST", "DELETE"]);
    });
    expect(world.dismissed).toEqual([]);
  });

  it("announces each event, the same words twice included", async () => {
    const { user } = setup();
    await findRow(one?.text);
    // Home has more than one live region (the composer's mentions have theirs).
    const live = () =>
      screen
        .getAllByRole("status")
        .filter((el) => el.classList.contains("sr-only"))
        .map((el) => el.textContent);
    await user.click(dismissOf(one?.text) as HTMLElement);
    await vi.waitFor(() => {
      expect(live()).toContain("Dismissed. Undo is available for a few seconds.");
    });
    await user.click(screen.getByRole("button", { name: "Undo" }));
    await vi.waitFor(() => {
      expect(live()).toContain("Suggestion restored.");
    });
  });
});

describe("Filling the box", () => {
  it("focuses the box again when the same suggestion is chosen again", async () => {
    serveCr({ stage: "none", suggestions: stored({ items: ONE ? [ONE] : [] }) });
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    const row = await findRow(one?.text);
    await user.click(row);
    const box = screen.getByRole("textbox", { name: "Describe a change in Commission FY27" });
    expect(box).toHaveFocus();
    await user.click(row);
    expect(box).toHaveFocus();
    expect((box as HTMLTextAreaElement).selectionStart).toBe(one?.text.length);
  });

  it("scrolls the box into view instantly under reduced motion, and smoothly otherwise", async () => {
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    const media = vi.spyOn(window, "matchMedia");
    media.mockImplementation(
      (query: string) =>
        ({ matches: query.includes("reduce"), media: query }) as unknown as MediaQueryList,
    );
    serveCr({ suggestions: stored() });
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    await user.click(await findRow(one?.text));
    expect(scroll).toHaveBeenLastCalledWith({ block: "center", behavior: "instant" });
    media.mockImplementation(
      (query: string) => ({ matches: false, media: query }) as unknown as MediaQueryList,
    );
    await user.click(await findRow(TWO?.text));
    expect(scroll).toHaveBeenLastCalledWith({ block: "center", behavior: "smooth" });
    scroll.mockRestore();
    media.mockRestore();
  });
});
