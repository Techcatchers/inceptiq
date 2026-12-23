import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serveCr, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { stored, SUGGESTIONS } from "@/test/cr-suggest-api";
import { HomePage } from "./HomePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

/** A note on screen, not its copy in the live region. */
const ON_SCREEN = { ignore: "[role=status], script, style" };

afterEach(() => {
  nav.push.mockClear();
  vi.useRealTimers();
});

const FIRST = SUGGESTIONS[0]?.text ?? "";
/** Wait on the visible text (cheap), then find its element by role once. */
async function findRole(role: "button" | "heading", name: string) {
  await screen.findByText(name);
  return screen.getByRole(role, { name });
}
/** Wait on the text (cheap), then find its row by role once. */
async function findFirstRow() {
  await screen.findByText(FIRST);
  return screen.getByRole("button", { name: `Suggestion: ${FIRST}` });
}
const section = () => screen.getByRole("region", { name: "Suggestions" });

/** Count the suggestions GETs, then pass them on to the world. */
function countReads() {
  const reads = { n: 0 };
  server.use(
    http.get("/api/projects/:pid/suggestions", () => {
      reads.n += 1;
      return undefined;
    }),
  );
  return reads;
}

describe("Home suggestions, with requests", () => {
  it("come after Recent: LOGIQ's line, the time, Refresh, and rows named and described", async () => {
    serveCr({ suggestions: stored() });
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    const row = await findFirstRow();
    const recent = screen.getByRole("heading", { name: "Recent" });
    const heading = screen.getByRole("heading", { name: "Suggestions" });
    expect(recent.compareDocumentPosition(heading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(row).toHaveAccessibleDescription(
      "Policy rule. Touches IQ Comp Plan · Plan Ver, IQ Comp Plan · Comm %, IQ Comp Plan · Close Date.",
    );
    expect(section()).toHaveTextContent("Suggested by LOGIQ from your connected systems.");
    expect(section()).toHaveTextContent("Last updated 16:21");
    expect(screen.getByRole("button", { name: "Refresh" })).toBeInTheDocument();
    // The first 3 of the 5; Show more draws the rest.
    expect(screen.getAllByRole("button", { name: "Dismiss suggestion" })).toHaveLength(3);
    await user.click(within(section()).getByRole("button", { name: "Show more" }));
    expect(screen.getAllByRole("button", { name: "Dismiss suggestion" })).toHaveLength(5);
    // A file reads as the repo, then its path; a function as the file, then its name.
    const file = within(section()).getByTitle(
      "erpnext · erpnext/controllers/selling_controller.py",
    );
    expect(file).toHaveTextContent("erpnext · erpnext/controllers/selling_controller.py");
    expect(
      within(section()).getByTitle("selling_controller.py · calculate_commission"),
    ).toBeVisible();
    // Never a request: no CR ID, status or risk on a row.
    expect(within(section()).queryByText(/CR-\d+/)).not.toBeInTheDocument();
  });

  it("show a viewer the list with no Refresh and no dismiss", async () => {
    serveCr({ suggestions: stored() });
    at("/");
    renderApp(<HomePage />, { role: "viewer" });
    expect(await findFirstRow()).toBeVisible();
    expect(screen.queryByRole("button", { name: "Refresh" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Dismiss suggestion" })).not.toBeInTheDocument();
    expect(section()).not.toHaveTextContent("Last updated");
  });

  it("keep the earlier set, said quietly, when the last refresh didn't finish", async () => {
    serveCr({ suggestions: stored({ state: "failed", failed_at: "2026-11-14T16:40:00Z" }) });
    at("/");
    renderApp(<HomePage />);
    expect(
      await screen.findByText(
        "The refresh at 16:40 didn't finish, so these are still the ones from 16:21.",
        ON_SCREEN,
      ),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: `Suggestion: ${FIRST}` })).toBeVisible();
  });

  it("show a viewer no section with nothing stored, and no one a section when the read fails", async () => {
    const world = serveCr({});
    at("/");
    const { unmount } = renderApp(<HomePage />, { role: "viewer" });
    expect(await findRole("heading", "Recent")).toBeVisible();
    expect(screen.queryByRole("region", { name: "Suggestions" })).not.toBeInTheDocument();
    unmount();
    world.suggestions = "fail";
    renderApp(<HomePage />);
    expect(await findRole("heading", "Recent")).toBeVisible();
    expect(screen.queryByRole("region", { name: "Suggestions" })).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("open the rest of a row's entries with +N more, and close them with Show fewer", async () => {
    serveCr({ suggestions: stored() });
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    await findFirstRow();
    const more = screen.getByRole("button", { name: "+1 more it touches" });
    const extra = within(section()).getByTitle("IQ Comp Plan · Close Date");
    expect(more).toHaveAttribute("aria-expanded", "false");
    expect(extra).not.toBeVisible();
    await user.click(more);
    expect(more).toHaveAttribute("aria-expanded", "true");
    expect(more).toHaveAccessibleName("Show fewer");
    expect(extra).toBeVisible();
    await user.click(more);
    expect(extra).not.toBeVisible();
  });
});

describe("Home suggestions, with requests and none stored", () => {
  it("show an editor the section to prepare some; Refresh keeps focus until the set arrives", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const world = serveCr({});
    at("/");
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    renderApp(<HomePage />, { role: "editor" });
    expect(
      await screen.findByText(
        "No suggestions yet. Refresh to prepare some from your connected systems.",
        ON_SCREEN,
      ),
    ).toBeVisible();
    expect(section()).not.toHaveTextContent(/Suggested by|Last updated/);
    const refresh = screen.getByRole("button", { name: "Refresh" });
    await user.click(refresh);
    expect(
      await screen.findByText("Preparing suggestions from your data…", ON_SCREEN),
    ).toBeVisible();
    expect(refresh).toHaveAccessibleName("Refreshing…");
    expect(refresh).toHaveAttribute("aria-disabled", "true");
    expect(refresh).toHaveFocus();
    world.suggestions = stored();
    await act(() => vi.advanceTimersByTimeAsync(5_000));
    expect(await screen.findByText("Suggestions updated.")).toBeInTheDocument();
    expect(await findFirstRow()).toBeVisible();
    expect(screen.getByRole("button", { name: "Refresh" })).toHaveFocus();
  });

  it("say quietly that the last run didn't work, with Refresh to try again", async () => {
    serveCr({
      suggestions: stored({
        state: "failed",
        generated_at: null,
        failed_at: "2026-11-14T16:40:00Z",
        items: [],
      }),
    });
    at("/");
    renderApp(<HomePage />);
    expect(
      await screen.findByText(
        "Suggestions from your data couldn't be prepared this time. You can try again.",
        ON_SCREEN,
      ),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeVisible();
  });

  it("show a preparing run as busy, without a skeleton", async () => {
    serveCr({ suggestions: stored({ state: "preparing", generated_at: null, items: [] }) });
    at("/");
    renderApp(<HomePage />);
    expect(
      await screen.findByText("Preparing suggestions from your data…", ON_SCREEN),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Refreshing…" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(section()).not.toHaveAttribute("aria-busy");
  });
});

describe("Home suggestions, refresh", () => {
  it("shows busy on a 409, never an error, and announces the new set once it's ready", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const world = serveCr({ suggestions: stored(), refreshStatus: 409 });
    at("/");
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    renderApp(<HomePage />);
    await user.click(await findRole("button", "Refresh"));
    const busy = await findRole("button", "Refreshing…");
    expect(busy).toHaveAttribute("aria-disabled", "true");
    // The list stays usable while it refreshes: only the skeleton's section is busy.
    expect(section()).not.toHaveAttribute("aria-busy");
    expect(
      screen.getByText(
        "Preparing new suggestions from your data… These stay until the new ones are ready.",
        ON_SCREEN,
      ),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: `Suggestion: ${FIRST}` })).toBeVisible();
    expect(section()).not.toHaveTextContent(/didn't start/);
    world.suggestions = stored({ generated_at: "2026-11-14T16:24:00Z" });
    await act(() => vi.advanceTimersByTimeAsync(5_000));
    expect(await screen.findByText("Suggestions updated.")).toBeInTheDocument();
    expect(section()).toHaveTextContent("Last updated 16:24");
    expect(screen.getByRole("button", { name: "Refresh" })).toBeVisible();
  });

  it("polls every 5 s only while preparing", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const world = serveCr({ suggestions: stored({ state: "preparing" }) });
    const reads = countReads();
    at("/");
    renderApp(<HomePage />);
    await findRole("button", "Refreshing…");
    const first = reads.n;
    await act(() => vi.advanceTimersByTimeAsync(5_000));
    expect(reads.n).toBe(first + 1);
    world.suggestions = stored();
    await act(() => vi.advanceTimersByTimeAsync(5_000));
    expect(await findRole("button", "Refresh")).toBeVisible();
    const settled = reads.n;
    await act(() => vi.advanceTimersByTimeAsync(20_000));
    expect(reads.n).toBe(settled);
  });

  it("stops polling after the component unmounts", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    serveCr({ suggestions: stored({ state: "preparing" }) });
    const reads = countReads();
    at("/");
    const { unmount } = renderApp(<HomePage />);
    await findRole("button", "Refreshing…");
    const before = reads.n;
    unmount();
    await act(() => vi.advanceTimersByTimeAsync(20_000));
    expect(reads.n).toBe(before); // no polls after unmount
  });

  it("keeps the Undo placeholder visible through a poll during refresh", async () => {
    // BUG (useSuggestionRows.ts ~line 41): `shown` is computed from live query items.
    // When the poll at 5 s returns items without the dismissed row (the backend has it marked),
    // the DismissedRow placeholder disappears before the 6 s Undo window closes.
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const world = serveCr({ suggestions: stored({ state: "preparing" }) });
    at("/");
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    renderApp(<HomePage />);
    await findFirstRow();
    const dismissBtn = screen
      .getAllByRole("button", { name: "Dismiss suggestion" })
      .find((b) => b.getAttribute("aria-describedby") === screen.getByText(FIRST).id);
    await user.click(dismissBtn as HTMLElement);
    expect(screen.getByRole("button", { name: "Undo" })).toBeVisible();
    // Wait for the dismiss POST to complete (world.dismissed is updated by the mock).
    await vi.waitFor(() => {
      expect((world.dismissed ?? []).length).toBeGreaterThan(0);
    });
    // Advance past the 5 s poll interval (Undo window is still open — 6 s).
    // The next GET excludes the dismissed row; the placeholder should still be shown.
    await act(() => vi.advanceTimersByTimeAsync(5_100));
    // This assertion fails today: the placeholder vanishes after the poll.
    expect(screen.getByRole("button", { name: "Undo" })).toBeVisible();
  });
});

describe("Home suggestions, no requests yet", () => {
  it("come under the chips, with no examples beside them", async () => {
    serveCr({ stage: "none", suggestions: stored() });
    at("/");
    renderApp(<HomePage />);
    expect(await findRole("heading", "No requests yet. Start from a suggestion:")).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Example:/ })).not.toBeInTheDocument();
  });

  it("never show general examples: with nothing synced an admin gets the section to prepare some", async () => {
    serveCr({ stage: "none" });
    at("/");
    renderApp(<HomePage />);
    expect(
      await screen.findByText(
        "No suggestions yet. Refresh to prepare some from your connected systems.",
        ON_SCREEN,
      ),
    ).toBeVisible();
    expect(screen.getByRole("heading", { name: "Suggestions" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeInTheDocument();
    expect(
      screen.queryByText(/Try one of these examples|General examples/),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Example:/ })).not.toBeInTheDocument();
  });

  it("show nothing when the read fails", async () => {
    serveCr({ stage: "none", suggestions: "fail" });
    const reads = countReads();
    at("/");
    renderApp(<HomePage />);
    await vi.waitFor(() => {
      expect(reads.n).toBeGreaterThan(0);
    });
    await screen.findByRole("textbox", { name: /Describe a change/ });
    expect(screen.queryByRole("region", { name: /Suggestions|No requests yet/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Example:/ })).not.toBeInTheDocument();
  });

  it("say quietly that a run couldn't prepare any, with Refresh", async () => {
    const world = serveCr({
      stage: "none",
      suggestions: stored({
        state: "failed",
        generated_at: null,
        failed_at: "2026-11-14T16:40:00Z",
        items: [],
      }),
    });
    at("/");
    const user = userEvent.setup();
    renderApp(<HomePage />);
    expect(
      await screen.findByText(
        "Suggestions from your data couldn't be prepared this time. You can try again.",
        ON_SCREEN,
      ),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Example:/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Refresh" }));
    // The first set is being prepared: the skeleton, as on any first run.
    expect(await screen.findByRole("region", { name: "No requests yet" })).toHaveAttribute(
      "aria-busy",
      "true",
    );
    expect(world.suggestions).toMatchObject({ state: "preparing" });
  });

  it("show a viewer nothing after a failed run", async () => {
    serveCr({
      stage: "none",
      suggestions: stored({ state: "failed", generated_at: null, items: [] }),
    });
    const reads = countReads();
    at("/");
    renderApp(<HomePage />, { role: "viewer" });
    await vi.waitFor(() => {
      expect(reads.n).toBeGreaterThan(0);
    });
    await screen.findByRole("textbox", { name: /Describe a change/ });
    expect(screen.queryByRole("region", { name: /Suggestions|No requests yet/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Refresh|Try again/ })).not.toBeInTheDocument();
  });

  it("show the skeleton while the first set is prepared", async () => {
    serveCr({
      stage: "none",
      suggestions: stored({ state: "preparing", generated_at: null, items: [] }),
    });
    at("/");
    renderApp(<HomePage />);
    expect(await screen.findByText("Preparing suggestions from your data…")).toBeVisible();
    expect(screen.getByRole("region", { name: "No requests yet" })).toHaveAttribute(
      "aria-busy",
      "true",
    );
  });
});
